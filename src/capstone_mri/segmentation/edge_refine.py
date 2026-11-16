"""Experimental native-T1 WM/GM boundary refinement and edge display.

Help/plan are standard-library only. MRI execution is compute-job only.
This consumes existing corrected labels; it does not run UNet inference.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
from capstone_mri.runtime import require_compute_job


def validate_weights(prior_weight, intensity_weight, smoothness_weight):
    """Reject invalid energy weights in both CLI and direct calls."""
    for name, value in [('prior-weight', prior_weight),
                        ('intensity-weight', intensity_weight),
                        ('smoothness-weight', smoothness_weight)]:
        if not math.isfinite(value) or value < 0:
            raise ValueError(f'{name} must be finite and nonnegative')
    if prior_weight == intensity_weight == smoothness_weight == 0:
        raise ValueError('At least one energy weight must be positive')


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def refine(t1, labels, edges, spacing, band_mm=1.0, iterations=10,
           prior_weight=1.5, intensity_weight=0.5, smoothness_weight=1.0):
    """Red/black ICM for a binary WM/GM Potts energy, with fixed interiors.

    Unary: capped robust Gaussian T1 cost plus cost for changing original class.
    Pairwise: six-neighbor disagreement weighted down at AFNI edges.
    GM subtypes are preserved except when converted to WM; newly GM voxels
    inherit the nearest original GM subtype. No topology guarantee is made.
    """
    validate_weights(prior_weight, intensity_weight, smoothness_weight)
    import numpy as np
    from scipy.ndimage import binary_erosion, distance_transform_edt
    if t1.ndim != 3 or t1.shape != labels.shape or t1.shape != edges.shape:
        raise ValueError('Inputs must be matching scalar 3D arrays')
    if not np.isfinite(t1).all() or not np.isfinite(edges).all() or (edges < 0).any():
        raise ValueError('Invalid image intensities or edges')
    if not np.isin(labels, [0, 1, 2, 3, 4, 5]).all():
        raise ValueError('Expected integer labels 0–5')
    wm, gm = labels == 1, np.isin(labels, [2, 3, 4])
    if not wm.any() or not gm.any():
        raise ValueError('Both WM and GM are required')
    domain = wm | gm
    band = ((wm & (distance_transform_edt(~gm, sampling=spacing) <= band_mm)) |
            (gm & (distance_transform_edt(~wm, sampling=spacing) <= band_mm)))
    # Exclude outer array faces so all six neighbors exist (no wrapping).
    for axis in range(3):
        sl = [slice(None)] * 3
        for end in [0, -1]:
            sl[axis] = end
            band[tuple(sl)] = False
    positions = np.flatnonzero(band)
    if not positions.size:
        raise ValueError('No WM/GM interface within requested band')
    coords = np.unravel_index(positions, labels.shape)
    parity = (coords[0] + coords[1] + coords[2]) % 2
    initial = wm.ravel()
    state = initial.copy()
    flat_t1 = t1.ravel()
    stats = []
    costs = []
    for mask in [gm, wm]:
        interior = binary_erosion(mask, iterations=1)
        values = t1[interior if interior.sum() >= 50 else mask]
        median = float(np.median(values))
        sigma = max(float(1.4826 * np.median(np.abs(values - median))), 1.0)
        stats.append({'median': median, 'robust_sigma': sigma, 'sample_voxels': int(values.size)})
        z = (flat_t1[positions] - median) / sigma
        costs.append(intensity_weight * (np.minimum(z * z / 2, 8) + np.log(sigma)))
    unary_gm = costs[0] + prior_weight * initial[positions]
    unary_wm = costs[1] + prior_weight * (~initial[positions])
    nonzero = edges[domain & (edges > 0)]
    if not nonzero.size:
        raise ValueError('No positive edges within tissue domain')
    scale = float(np.percentile(nonzero, 95))
    edge = edges.ravel()
    flat_domain = domain.ravel()
    offsets = [labels.shape[1] * labels.shape[2], labels.shape[2], 1]
    neighbors, weights = [], []
    for axis, offset in enumerate(offsets):
        for sign in [-1, 1]:
            n = positions + sign * offset
            strength = (edge[positions] + edge[n]) / (2 * scale)
            w = smoothness_weight * np.exp(-4 * strength ** 2) * flat_domain[n] / spacing[axis]
            neighbors.append(n)
            weights.append(w)
    flips = []
    for _ in range(iterations):
        count = 0
        for color in [0, 1]:
            choose = parity == color
            c0, c1 = unary_gm.copy(), unary_wm.copy()
            for n, w in zip(neighbors, weights):
                c0 += w * state[n]
                c1 += w * (~state[n])
            # Retain state for exact ties; each parity pass cannot increase energy.
            proposed = state[positions].copy()
            proposed[c1 < c0 - 1e-7] = True
            proposed[c0 < c1 - 1e-7] = False
            idx = positions[choose]
            count += int(np.count_nonzero(state[idx] != proposed[choose]))
            state[idx] = proposed[choose]
        flips.append(count)
        if not count:
            break
    result = labels.copy()
    final_wm = state.reshape(labels.shape)
    result[domain & final_wm] = 1
    new_gm = wm & ~final_wm
    if new_gm.any():
        indices = distance_transform_edt(~gm, return_distances=False, return_indices=True)
        result[new_gm] = labels[tuple(i[new_gm] for i in indices)]
    changed = result != labels
    assert not np.any(changed & ~band)
    assert np.array_equal(result[~domain], labels[~domain])
    return result, changed, band, {'band_mm': band_mm, 'iterations_requested': iterations,
        'flips_per_iteration': flips, 'converged': flips[-1] == 0, 'candidate_voxels': int(positions.size),
        'changed_voxels': int(changed.sum()), 'wm_to_gm': int(new_gm.sum()),
        'gm_to_wm': int((gm & final_wm).sum()), 'gm_wm_intensity_statistics': stats,
        'edge_scale_p95': scale, 'prior_weight': prior_weight,
        'intensity_weight': intensity_weight, 'smoothness_weight': smoothness_weight}


def execute(args):
    require_compute_job()
    import nibabel as nib
    import numpy as np
    out = Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=False)
    t1path, labelpath = Path(args.t1).resolve(), Path(args.labels).resolve()
    source_hashes = {'t1': sha256(t1path), 'labels': sha256(labelpath)}
    for key in ['t1', 'labels']:
        expected = getattr(args, key + '_sha256')
        if expected and source_hashes[key] != expected:
            raise ValueError(key + ' SHA256 mismatch')
    edgepath = Path(args.edges).resolve() if args.edges else out / 'T1_edges.nii.gz'
    if not args.edges:
        subprocess.run(['3dedge3', '-datum', 'float', '-prefix', str(edgepath), '-input', str(t1path)], check=True)
    source_hashes['edges'] = sha256(edgepath)
    if args.edges_sha256 and source_hashes['edges'] != args.edges_sha256:
        raise ValueError('edges SHA256 mismatch')
    images = [nib.load(p) for p in [t1path, labelpath, edgepath]]
    ref = images[0]
    if len(ref.shape) != 3 or ref.header.get_xyzt_units()[0] != 'mm':
        raise ValueError('Expected 3D native-T1 grid in mm')
    basis = ref.affine[:3, :3]
    lengths = np.linalg.norm(basis, axis=0)
    if not np.allclose((basis / lengths).T @ (basis / lengths), np.eye(3), atol=1e-5):
        raise ValueError('Sheared grid unsupported')
    for image in images[1:]:
        if image.shape != ref.shape or not np.allclose(image.affine, ref.affine, atol=1e-5):
            raise ValueError('Grid mismatch: no implicit resampling')
    t1, labels, edges = [im.get_fdata(dtype=np.float32) for im in images]
    result, changed, band, report = refine(
        t1, labels, edges, lengths, args.band_mm, args.iterations,
        prior_weight=args.prior_weight, intensity_weight=args.intensity_weight,
        smoothness_weight=args.smoothness_weight)
    labels = labels.astype(np.uint8)
    result = result.astype(np.uint8)
    def save(name, array):
        header = ref.header.copy()
        header.set_data_dtype(array.dtype)
        nib.save(nib.Nifti1Image(array, ref.affine, header), out / name)
    save('segmentation_refined_experimental.nii.gz', result)
    save('changed_voxels.nii.gz', changed.astype(np.uint8))
    save('refinement_band.nii.gz', band.astype(np.uint8))
    tissue = np.isin(labels, [1, 2, 3, 4])
    threshold = float(np.percentile(edges[tissue & (edges > 0)], 90))
    display_edges = (edges >= threshold) & tissue
    save('edges_display_mask.nii.gz', display_edges.astype(np.uint8))
    palette = np.array([[0,0,0],[245,245,245],[210,110,70],[160,110,210],[230,190,70],[70,70,70]], dtype=np.uint8)
    rgb = palette[result]
    rgb[display_edges] = [0,255,255]
    packed = np.empty(result.shape, dtype=[('R','u1'),('G','u1'),('B','u1')])
    for i, channel in enumerate(['R','G','B']):
        packed[channel] = rgb[..., i]
    save('segmentation_with_edges_RGB.nii.gz', packed)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    valid_z = np.flatnonzero(tissue.sum(axis=(0,1)) > 100)
    slices = valid_z[np.linspace(0.15, 0.85, 5).__mul__(len(valid_z)-1).astype(int)]
    vmin, vmax = np.percentile(t1[tissue], [2, 98])
    fig, axes = plt.subplots(3, 5, figsize=(15,9), facecolor='black')
    for col, z in enumerate(slices):
        for row in range(3):
            ax = axes[row,col]
            ax.imshow(t1[:,:,z].T, origin='lower', cmap='gray', vmin=vmin, vmax=vmax)
            if row < 2:
                overlay = np.zeros((*result.shape[:2],4), dtype=float)
                layer = labels[:,:,z] if row == 0 else result[:,:,z]
                overlay[...,:3] = palette[layer] / 255
                overlay[...,3] = np.isin(layer,[1,2,3,4]) * .45
                if row == 1:
                    overlay[display_edges[:,:,z]] = [0,1,1,1]
                ax.imshow(overlay.transpose(1,0,2), origin='lower')
            else:
                ax.imshow(np.ma.masked_where(~changed[:,:,z].T, changed[:,:,z].T), origin='lower', cmap='autumn', vmin=0, vmax=1)
            ax.set_title(f'{["Original", "Refined + edges", "Changed voxels"][row]} | z={z}', color='white', fontsize=10)
            ax.axis('off')
    fig.tight_layout()
    fig.savefig(out/'comparison.png', dpi=140, facecolor='black')
    plt.close(fig)
    report.update(status='complete', experimental=True, anatomical_improvement_validated=False,
        job_id=os.environ['SLURM_JOB_ID'], created_utc=datetime.now(timezone.utc).isoformat(),
        inputs=dict(t1=str(t1path), labels=str(labelpath), edges=str(edgepath)), input_sha256=source_hashes,
        shape=list(ref.shape), voxel_size_mm=lengths.tolist(), edge_display_percentile=90,
        edge_display_threshold=threshold, labels={0:'background',1:'WM',2:'cortical GM',3:'cerebellar GM',4:'subcortical GM',5:'other'},
        method='Constrained red/black ICM, robust T1 unary + original-label prior + AFNI-edge-weighted Potts smoothness; no topology guarantee',
        output_sha256={p.name:sha256(p) for p in out.iterdir() if p.is_file()})
    (out/'COMPLETED.json').write_text(json.dumps(report, indent=2)+'\n')
    (out/'README.txt').write_text('Experimental edge-guided WM/GM boundary refinement; not independently validated.\n'
        'segmentation_refined_experimental.nii.gz: integer tissue labels for review.\n'
        'segmentation_with_edges_RGB.nii.gz: display only; cyan edges painted over label colors. NEVER use as a tissue label input.\n'
        'edges_display_mask.nii.gz: top 10% positive AFNI edge strengths inside original WM/GM; threshold is for display only.\n'
        'changed_voxels.nii.gz: all voxels whose tissue label changed.\n'
        'Only the original WM/GM interface band was eligible; background/other frozen. GM subtypes not separately refined.\n'
        'No segmentation inference or tractography was rerun. See COMPLETED.json for inputs, parameters, hashes and change counts.\n')
    print(json.dumps(report, indent=2))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['t1', 'labels', 'output']:
        p.add_argument('--'+name, required=True)
    p.add_argument('--edges', help='Existing native-T1 AFNI edges; otherwise run 3dedge3')
    for name in ['t1','labels','edges']:
        p.add_argument('--'+name+'-sha256')
    p.add_argument('--band-mm', type=float, default=1.0)
    p.add_argument('--iterations', type=int, default=10)
    p.add_argument('--prior-weight', type=float, default=1.5,
                   help='Penalty for changing the original tissue class (default: 1.5)')
    p.add_argument('--intensity-weight', type=float, default=0.5,
                   help='Weight of the T1 tissue-intensity costs (default: 0.5)')
    p.add_argument('--smoothness-weight', type=float, default=1.0,
                   help='Neighbor agreement weight; lower values reduce smoothing (default: 1.0)')
    p.add_argument('--execute', action='store_true')
    args = p.parse_args(argv)
    if not 0 < args.band_mm <= 2 or not 1 <= args.iterations <= 50:
        p.error('band-mm must be in (0,2]; iterations must be 1–50')
    try:
        validate_weights(args.prior_weight, args.intensity_weight, args.smoothness_weight)
    except ValueError as error:
        p.error(str(error))
    if args.execute:
        execute(args)
    else:
        print(json.dumps({'mode':'plan only','arguments':vars(args), 'scope':'experimental WM/GM interface only; existing segmentation required'}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
