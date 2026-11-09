"""Experimental WM/GM-guided tracking from explicitly reviewed corrected labels.

Plan/help use the standard library. Execution requires an allocated compute job.
No old tissue masks are loaded, and no CSF estimate is created.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path

from capstone_mri.runtime import require_compute_job


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def load_config(path):
    path = Path(path).resolve()
    cfg = json.loads(path.read_text())
    if cfg.get('wm_labels') != [1] or cfg.get('gm_labels') != [2, 3, 4]:
        raise ValueError('This experimental runner supports only the reviewed Mono UNet mapping: WM=1; GM=2,3,4')
    if cfg.get('excluded_labels') != [0, 5]:
        raise ValueError('Background 0 and other 5 must be explicitly excluded; neither is a pure CSF estimate')
    review = cfg.get('alignment_review', {})
    if review.get('accepted') is not True or not review.get('evidence'):
        raise ValueError('A completed alignment audit and explicit review evidence are required')
    for key in ['source_labels', 'aligned_labels', 'alignment_audit', 'reference', 'fodf', 'output_root']:
        p = Path(cfg[key]).expanduser()
        cfg[key] = str((path.parent / p).resolve() if not p.is_absolute() else p.resolve())
    for key in ['source_labels', 'aligned_labels', 'alignment_audit']:
        digest = cfg.get(key + '_sha256', '')
        if len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
            raise ValueError(f'Pin the reviewed {key} SHA256')
    for key in ['left_atlas', 'right_atlas', 'sphere_vertices']:
        if cfg.get(key):
            p = Path(cfg[key]).expanduser()
            cfg[key] = str((path.parent / p).resolve() if not p.is_absolute() else p.resolve())
    return cfg


def load_sphere(cfg):
    """Preserve the supplied row order; reject antipodal deduplication/reordering."""
    import numpy as np
    from dipy.core.sphere import HemiSphere, Sphere
    from dipy.data import get_sphere
    if not cfg.get('sphere_vertices'):
        return HemiSphere.from_sphere(get_sphere(name='repulsion724'))
    vertices = np.loadtxt(cfg['sphere_vertices'])
    if (vertices.ndim != 2 or vertices.shape[1] != 3 or len(vertices) < 4 or
            not np.isfinite(vertices).all() or
            not np.allclose(np.linalg.norm(vertices, axis=1), 1, atol=1e-3, rtol=0) or
            len(np.unique(np.round(vertices,6),axis=0)) != len(vertices)):
        raise ValueError('Sphere vertices must be distinct finite unit vectors (N x 3 text)')
    if cfg.get('sphere_coordinate_frame') != 'voxel' or not cfg.get('sphere_ordering_evidence'):
        raise ValueError('Document fODF sphere vertex ordering and voxel coordinate frame')
    kind = cfg.get('sphere_type')
    if kind not in ['hemisphere','sphere']:
        raise ValueError('Declare sphere_type as hemisphere or sphere')
    sphere = HemiSphere(xyz=vertices) if kind=='hemisphere' else Sphere(xyz=vertices)
    if len(sphere.vertices) != len(vertices) or not np.allclose(np.abs(np.sum(sphere.vertices*vertices,axis=1)),1,atol=1e-3,rtol=0):
        raise ValueError('Sphere construction changed sample count/order; check antipodal duplicates')
    return sphere


def execute(cfg, stride, max_seeds):
    require_compute_job()
    for key in ['source_labels', 'aligned_labels', 'alignment_audit']:
        if sha256(cfg[key]) != cfg[key + '_sha256']:
            raise ValueError(f'{key} changed since review; refusing tracking')
    import importlib.metadata as md
    import numpy as np
    import nibabel as nib
    from dipy.direction import ProbabilisticDirectionGetter
    from dipy.tracking import utils
    from dipy.tracking.local_tracking import ParticleFilteringTracking
    from dipy.tracking.stopping_criterion import CmcStoppingCriterion
    from dipy.tracking.streamline import Streamlines
    from dipy.io.stateful_tractogram import StatefulTractogram, Space
    from dipy.io.streamline import save_trk

    ref = nib.load(cfg['reference'])
    label_image = nib.load(cfg['aligned_labels'])
    if len(ref.shape) != 3 or label_image.shape != ref.shape or not np.allclose(label_image.affine, ref.affine):
        raise ValueError('Reviewed labels must already match the 3D diffusion reference; no implicit resampling')
    labels = label_image.get_fdata()
    if not np.isfinite(labels).all() or not np.all(labels == np.rint(labels)) or not set(np.unique(labels)).issubset(set(range(6))):
        raise ValueError('Invalid labels; expected finite integer IDs 0..5')
    wm = labels == 1
    gm = np.isin(labels, [2, 3, 4])
    excluded = ~(wm | gm)
    if not wm.any() or not gm.any():
        raise ValueError('Both WM and GM must be present')
    sphere = load_sphere(cfg)
    fodf_image = nib.load(cfg['fodf'])
    if fodf_image.shape != ref.shape + (len(sphere.vertices),) or not np.allclose(fodf_image.affine, ref.affine):
        raise ValueError('fODF/sphere/reference geometry mismatch')
    seeds = utils.seeds_from_mask(wm, ref.affine, density=2)[::stride]
    if max_seeds is not None and len(seeds) > max_seeds:
        seeds = seeds[np.random.default_rng(42).choice(len(seeds), max_seeds, replace=False)]
    out = Path(cfg['output_root']) / ('corrected_' + os.environ['SLURM_JOB_ID'] + '_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    out.mkdir(parents=True, exist_ok=False)
    params = dict(max_cross=3, maxlen=200, pft_back_tracking_dist=1, pft_front_tracking_dist=.5, particle_count=15, return_all=False, random_seed=42)
    record = {'job_id': os.environ['SLURM_JOB_ID'], 'configuration': cfg, 'seed_stride': stride, 'max_seeds': max_seeds, 'seed_count': len(seeds), 'step_size_mm': .2, 'max_angle_degrees': 30, 'sphere': cfg.get('sphere_vertices', 'HemiSphere(repulsion724); supplied fODF vertex ordering assumed as in baseline'), 'tracking': params, 'tissue_policy': 'WM=1 seeds/continuation; GM=2,3,4 valid termination; 0,5 invalid/excluded. Hard anatomical labels, not measured tissue fractions. No pure CSF estimate.', 'versions': {p: md.version(p) for p in ['numpy', 'nibabel', 'dipy']}}
    (out / 'parameters.json').write_text(json.dumps(record, indent=2)+'\n')
    for name, mask in [('wm', wm), ('gm', gm), ('excluded_not_csf', excluded)]:
        nib.save(nib.Nifti1Image(mask.astype(np.uint8), ref.affine), out / (name + '_mask.nii.gz'))
    print('Output:', out, 'Seeds:', len(seeds), flush=True)
    odf = fodf_image.get_fdata()
    for z in range(odf.shape[2]):
        if not np.isfinite(odf[:, :, z, :]).all() or odf[:, :, z, :].min() < 0:
            raise ValueError('Nonfinite or negative fODF')
    # Direct include/exclude maps avoid misrepresenting the non-WM/GM region as CSF.
    criterion = CmcStoppingCriterion(gm.astype(float), excluded.astype(float), step_size=.2, average_voxel_size=float(np.mean(ref.header.get_zooms())))
    direction = ProbabilisticDirectionGetter.from_pmf(odf, max_angle=30, sphere=sphere)
    tracks = Streamlines(ParticleFilteringTracking(direction, criterion, seeds, ref.affine, step_size=.2, **params))
    if not len(tracks):
        raise ValueError('Tracking generated no streamlines; no completion marker written')
    save_trk(StatefulTractogram(tracks, ref, Space.RASMM), str(out / 'tractography.trk'))
    lengths = np.array([np.linalg.norm(np.diff(t, axis=0), axis=1).sum() for t in tracks])
    summary = {'streamlines': len(tracks), 'seed_count': len(seeds), 'length_mm_min_p25_median_p75_max': np.percentile(lengths, [0,25,50,75,100]).tolist() if len(lengths) else None, 'corrected_segmentation_used': True}
    (out / 'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    for side in ['left', 'right']:
        if not cfg.get(side + '_atlas'):
            continue
        image = nib.load(cfg[side + '_atlas'])
        if image.shape != ref.shape or not np.allclose(image.affine, ref.affine):
            raise ValueError('Atlas geometry mismatch')
        raw = image.get_fdata()
        if not np.isfinite(raw).all() or not np.all(raw == np.rint(raw)) or raw.min() < 0:
            raise ValueError('Invalid atlas labels')
        if raw.max() > 10000:
            raise ValueError('Atlas IDs exceed supported dense matrix range (10000)')
        atlas = raw.astype(np.int32)
        matrix = utils.connectivity_matrix(tracks, ref.affine, atlas, symmetric=True, return_mapping=False)
        np.save(out / (side + '_all_labels.npy'), matrix)
        # Preserve numeric IDs; anatomical name provenance has not been verified.
        import csv
        ids = np.unique(atlas[atlas > 0]).tolist()
        with (out / (side + '_label_ids.csv')).open('w') as f:
            writer = csv.writer(f)
            writer.writerow(['label_id'] + ids)
            for k in ids:
                writer.writerow([k] + [int(matrix[k,j]) if k != j else 0 for j in ids])
    density = utils.density_map(tracks, ref.affine, ref.shape)
    nib.save(nib.Nifti1Image(density.astype(np.int32), ref.affine), out / 'density_map.nii.gz')
    (out / 'COMPLETED.json').write_text(json.dumps(summary, indent=2)+'\n')
    print(json.dumps(summary), flush=True)
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config', required=True)
    p.add_argument('--seed-stride', type=int, default=1)
    p.add_argument('--max-seeds', type=int)
    p.add_argument('--execute', action='store_true')
    args = p.parse_args(argv)
    if args.seed_stride < 1 or (args.max_seeds is not None and args.max_seeds < 1):
        p.error('Seed stride and optional maximum seed count must be positive')
    cfg = load_config(args.config)
    if not args.execute:
        print(json.dumps({'mode': 'plan only', 'configuration': cfg, 'seed_stride': args.seed_stride, 'max_seeds': args.max_seeds}, indent=2))
        return 0
    execute(cfg, args.seed_stride, args.max_seeds)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
