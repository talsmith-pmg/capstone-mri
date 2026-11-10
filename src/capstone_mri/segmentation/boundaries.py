"""AFNI boundary highlighting on segmentation labels, separate from T1 edges.

Scientific execution requires a compute allocation. Importing is lightweight.
"""
import json
import os
from pathlib import Path
import subprocess
from capstone_mri.runtime import require_compute_job
from capstone_mri.pipeline.config import sha256


def execute(labels_path, output):
    require_compute_job()
    import nibabel as nib
    import numpy as np
    source = Path(labels_path).resolve()
    out = Path(output).resolve()
    source_hash = sha256(source)
    image = nib.load(source)
    labels = image.get_fdata(dtype=np.float32)
    if (labels.ndim != 3 or not np.isfinite(labels).all() or
            not np.isin(labels, range(6)).all() or not np.any(labels > 0)):
        raise ValueError('Boundary detection requires nonempty finite integer labels 0–5')
    if (not np.isfinite(image.affine).all() or
            abs(np.linalg.det(image.affine[:3, :3])) < 1e-8 or
            image.header.get_xyzt_units()[0] != 'mm'):
        raise ValueError('Segmentation must have valid spatial geometry in mm')
    out.mkdir(parents=True, exist_ok=False)

    def save(path, data):
        header = image.header.copy()
        header.set_data_dtype(data.dtype)
        header.set_slope_inter(None, None)
        nib.save(nib.Nifti1Image(data, image.affine, header), path)

    staged = out/'segmentation_labels_float32.nii.gz'
    save(staged, labels)
    if not np.array_equal(nib.load(staged).get_fdata(dtype=np.float32), labels):
        raise ValueError('Staging changed segmentation values')
    edges_path = out/'segmentation_edges.nii.gz'
    command = ['3dedge3', '-verbose', '-datum', 'float', '-scale_floats', '1000',
               '-prefix', str(edges_path), '-input', str(staged)]
    with (out/'afni.log').open('w') as log:
        subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
    edge_image = nib.load(edges_path)
    if edge_image.shape != image.shape or not np.allclose(edge_image.affine, image.affine, rtol=0, atol=1e-5):
        raise ValueError('AFNI segmentation-edge output geometry mismatch')
    edges = edge_image.get_fdata(dtype=np.float32)
    if not np.isfinite(edges).all() or (edges < 0).any() or not (edges > 0).any():
        raise ValueError('AFNI returned empty, negative or nonfinite segmentation edges')
    mask = edges > 0
    save(out/'segmentation_edges_mask.nii.gz', mask.astype(np.uint8))
    preview(labels, mask, out/'segmentation_edges_preview.png')
    if sha256(source) != source_hash:
        raise ValueError('Source segmentation changed during boundary detection')
    report = dict(status='complete', job_id=os.environ.get('SLURM_JOB_ID'),
        source=str(source), source_sha256=source_hash,
        input_kind='segmentation labels, not T1 intensities',
        shape=list(image.shape), voxel_size_mm=list(map(float, image.header.get_zooms())),
        labels=np.unique(labels).tolist(), nonzero_edge_voxels=int(mask.sum()),
        edge_min=float(edges.min()), edge_max=float(edges.max()), command=command,
        scaling='Float32 copy preserves 0–5 values; -scale_floats 1000 avoids small-range truncation. AFNI undoes scaling in output.',
        note='Boundary highlighting only; tissue labels unchanged. Edge strengths depend on categorical label encoding, not anatomical confidence.',
        output_sha256={p.name:sha256(p) for p in out.iterdir() if p.is_file()})
    (out/'COMPLETED.json').write_text(json.dumps(report, indent=2)+'\n')
    return edges_path


def preview(labels, mask, path):
    import numpy as np
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    palette = ['black', '#ededed', '#da8059', '#ab78d5', '#ebc84c', '#535353']
    indices = np.flatnonzero((labels > 0).sum(axis=(0, 1)))
    slices = indices[np.rint(np.linspace(.15, .85, 5)*(len(indices)-1)).astype(int)]
    fig, axes = plt.subplots(2, 5, figsize=(15, 7), facecolor='black')
    for col, z in enumerate(slices):
        for row in [0, 1]:
            ax = axes[row, col]
            ax.imshow(labels[:, :, z].T, origin='lower', cmap=ListedColormap(palette),
                      vmin=0, vmax=5, interpolation='nearest')
            if row:
                overlay = np.zeros((*labels.shape[:2], 4), dtype=np.float32)
                overlay[mask[:, :, z]] = [0, 1, 1, 1]
                ax.imshow(overlay.transpose(1, 0, 2), origin='lower', interpolation='nearest')
            title = 'Segmentation' if row == 0 else 'Segmentation + AFNI edges'
            ax.set_title(f'{title} | z={z}', color='white', fontsize=10)
            ax.axis('off')
    fig.suptitle('AFNI 3dedge3 input: segmentation labels (0–5)', color='white')
    fig.tight_layout()
    fig.savefig(path, dpi=140, facecolor='black')
    plt.close(fig)
