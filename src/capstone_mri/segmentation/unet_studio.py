#!/usr/bin/env python3
"""Run the pinned UNet-Studio rhesus T1 model without modifying source images.

Only the packaged 2025-09 CLI is supported. Plan is the default.
--run requires an allocated Linux Slurm compute job; local inference is blocked.
The five tissue labels are not a GM/WM/CSF partial-volume model.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import sys
import time

import nibabel as nib
import numpy as np

from capstone_mri.paths import project_root
from capstone_mri.runtime import require_compute_job
HERE = project_root() / "configs/segmentation"
LABELS = {0: 'unclassified_background', 1: 'wm', 2: 'gm_cortical',
          3: 'gm_cerebellar', 4: 'gm_subcortical', 5: 'others_not_csf'}
MODEL_SHA = '63cb5871b34c5e0e21f7991ad4abce7be8245ad0cfcc3eea1da1ed0007b6bd86'


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def load_config(path):
    path = Path(path).resolve()
    cfg = json.loads(path.read_text())
    for k in ['t1', 'executable', 'model', 'output_root']:
        p = Path(cfg[k]).expanduser()
        cfg[k] = str((path.parent / p).resolve() if not p.is_absolute() else p.resolve())
    if cfg.get('interface') != 'packaged-2025-09':
        raise ValueError('Unsupported interface. Current main uses a different CLI; use the pinned package.')
    threshold = cfg.get('prob_threshold', 0.5)
    if not isinstance(threshold, (float, int)) or not 0 < threshold < 1:
        raise ValueError('prob_threshold must be between 0 and 1, exclusive')
    for k, default in [('max_rss_mib', 2304), ('timeout_seconds', 1200), ('threads', 1),
                       ('reserve_disk_mib', 256)]:
        cfg.setdefault(k, default)
        if not isinstance(cfg[k], int) or cfg[k] <= 0:
            raise ValueError(f'{k} must be a positive integer')
    return cfg


def inspect_t1(path):
    im = nib.load(path)
    if len(im.shape) != 3 or min(im.shape) < 2:
        raise ValueError(f'T1 must be a scalar 3D NIfTI, got {im.shape}')
    if not np.isfinite(im.affine).all() or abs(np.linalg.det(im.affine[:3, :3])) < 1e-8:
        raise ValueError('T1 has invalid/singular spatial affine')
    if not (int(im.header['qform_code']) or int(im.header['sform_code'])):
        raise ValueError('T1 has no coded spatial transform; resolve orientation first')
    if im.header.get_xyzt_units()[0] != 'mm':
        raise ValueError('T1 spatial units must be millimetres')
    zooms = np.asarray(im.header.get_zooms())
    if not np.isfinite(zooms).all() or (zooms <= 0).any():
        raise ValueError('T1 has invalid voxel sizes')
    # No oblique resampling is hidden in this runner. Canonicalization is lossless flips/permutations.
    directions = im.affine[:3, :3] / np.linalg.norm(im.affine[:3, :3], axis=0)
    if not np.allclose(np.abs(directions).max(axis=0), 1, atol=1e-4):
        raise ValueError('Oblique T1: review/reorient explicitly before using this axial-model runner')
    positive = False
    for z in range(im.shape[2]):
        a = np.asarray(im.dataobj[:, :, z])
        if not np.isfinite(a).all():
            raise ValueError(f'T1 contains nonfinite intensities at slice {z}')
        positive |= bool((a > 0).any())
    if not positive:
        raise ValueError('T1 contains no positive intensities')
    return im, {'shape': list(im.shape), 'zooms_mm': zooms.tolist(),
                'axes': list(nib.aff2axcodes(im.affine)), 'affine_RAS_mm': im.affine.tolist(),
                'qform_code': int(im.header['qform_code']), 'sform_code': int(im.header['sform_code'])}


def build_command(cfg, staged_t1):
    # Verified against the actual Mac binary and release-era evaluate.cpp.
    return [cfg['executable'], '--action=evaluate', f'--image={staged_t1}',
            f"--network={cfg['model']}", '--device=cpu', '--output_format=0',
            f"--prob_threshold={cfg.get('prob_threshold', 0.5)}", '--match_resolution=1',
            '--match_fov=1', '--match_orientation=0']


def plan(cfg):
    im, geometry = inspect_t1(cfg['t1'])
    errors = []
    fingerprints = {}
    for k in ['executable', 'model']:
        p = Path(cfg[k])
        if not p.is_file():
            errors.append(f'Missing {k}: {p}. Configure the external executable/model as described in docs/SETUP.md.')
            continue
        fingerprints[k] = sha256(p)
        expected = cfg.get(k + '_sha256')
        if not expected or fingerprints[k] != expected:
            errors.append(f'{k} checksum differs from the pinned configuration; review the package/model before changing the pin')
    if Path(cfg['executable']).exists() and not os.access(cfg['executable'], os.X_OK):
        errors.append('UNet-Studio executable has no execute permission')
    if cfg.get('model_sha256') != MODEL_SHA:
        errors.append('This label mapping is verified only for the pinned historical rhesus model')
    output = Path(cfg['output_root'])
    # Reject direct output into the source-image directory or its children.
    if output == Path(cfg['t1']).parent or Path(cfg['t1']).parent in output.parents:
        errors.append('output_root must be outside the source image directory')
    probe = output
    while not probe.exists():
        probe = probe.parent
    free = shutil.disk_usage(probe).free
    # Source staging + uncompressed labels/mask workspace + a disk reserve; estimates, not allocation.
    estimate = int(np.prod(im.shape)) * 4 + Path(cfg['t1']).stat().st_size
    required = estimate + cfg['reserve_disk_mib'] * 1024**2
    if free < required:
        errors.append(f'Insufficient disk: need approximately {required / 1024**2:.0f} MiB; free {free / 1024**2:.0f} MiB')
    result = {'ready': not errors, 'errors': errors, 't1': cfg['t1'], 'input_geometry': geometry,
              'fingerprints': fingerprints, 'command_example': build_command(cfg, '<new-run>/input/T1_RAS.nii.gz'),
              'disk_free_mib': round(free / 1024**2), 'estimated_disk_required_mib': round(required / 1024**2),
              'model_status': 'Historical official model removed from current upstream; experimental',
              'output_space': 'original structural T1 voxel grid; no diffusion registration',
              'gm_policy': 'GM combines labels 2, 3, 4; separate components are also retained',
              'csf_policy': 'No CSF mask is created; class 5 is others, not pure CSF'}
    return result


def stop_process(proc):
    if proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
        except ProcessLookupError:
            proc.wait()


def run_backend(command, run, cfg):
    env = os.environ.copy()
    for k in ['OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS',
              'VECLIB_MAXIMUM_THREADS', 'NUMEXPR_NUM_THREADS']:
        env[k] = str(cfg['threads'])
    env['QT_QPA_PLATFORM'] = 'offscreen'
    start = time.monotonic()
    peak = 0
    outcome = {'device': 'cpu', 'thread_environment': {k: env[k] for k in env if k.endswith('NUM_THREADS') or k == 'VECLIB_MAXIMUM_THREADS'},
               'rss_limit_mib': cfg['max_rss_mib'], 'rss_monitor': 'sampled child RSS; not a hard kernel allocation limit'}
    with (run / 'backend.log').open('w') as log:
        proc = subprocess.Popen(command, cwd=run, env=env, stdout=log, stderr=subprocess.STDOUT,
                                start_new_session=True)
        try:
            while proc.poll() is None:
                ps = subprocess.run(['ps', '-o', 'rss=', '-p', str(proc.pid)], capture_output=True, text=True)
                if ps.stdout.strip():
                    rss = int(ps.stdout.strip()) * 1024
                    peak = max(peak, rss)
                    if rss > cfg['max_rss_mib'] * 1024**2:
                        raise RuntimeError(f'Backend exceeded {cfg["max_rss_mib"]} MiB RSS limit; use a compute node for a larger run')
                if time.monotonic() - start > cfg['timeout_seconds']:
                    raise RuntimeError('Backend timed out; see backend.log')
                time.sleep(0.5)
            outcome['returncode'] = proc.returncode
            if proc.returncode != 0:
                raise RuntimeError(f'UNet-Studio exited with status {proc.returncode}; see backend.log')
        finally:
            stop_process(proc)
            outcome.update(elapsed_seconds=round(time.monotonic() - start, 2),
                           sampled_peak_child_rss_mib=round(peak / 1024**2, 1))
            write_json(run / 'resources.json', outcome)


def validate_labels(im, reference):
    if im.shape != reference.shape or not np.allclose(im.affine, reference.affine, atol=1e-4, rtol=0):
        raise ValueError('Backend label grid differs from staged T1; refusing header copying or implicit resampling')
    a = np.asanyarray(im.dataobj)
    if not np.isfinite(a).all() or not np.equal(a, np.rint(a)).all():
        raise ValueError('Backend output must contain finite integer labels')
    values = set(np.unique(a).tolist())
    if not values.issubset(LABELS):
        raise ValueError(f'Unexpected backend labels: {values}; expected 0..5')
    if 1 not in values or 2 not in values:
        raise ValueError('No WM or cortical GM returned; inspect backend/model/orientation')
    return a.astype(np.uint8)


def save_labels(data, reference, path):
    h = reference.header.copy()
    h.set_data_dtype(np.uint8)
    h.set_slope_inter(None, None)
    h['descrip'] = b'Experimental UNet-Studio rhesus T1; see run.json'
    out = nib.Nifti1Image(data.astype(np.uint8, copy=False), reference.affine, h)
    out.set_qform(reference.get_qform(), int(reference.header['qform_code']))
    out.set_sform(reference.get_sform(), int(reference.header['sform_code']))
    nib.save(out, path)


def restore_to_native(labels, staged, native):
    transform = nib.orientations.ornt_transform(nib.orientations.io_orientation(staged.affine),
                                               nib.orientations.io_orientation(native.affine))
    result = nib.orientations.apply_orientation(labels, transform)
    affine = staged.affine @ nib.orientations.inv_ornt_aff(transform, labels.shape)
    if result.shape != native.shape or not np.allclose(affine, native.affine, atol=1e-4, rtol=0):
        raise ValueError('Lossless orientation reversal did not restore native geometry')
    return result


def make_qc(t1, labels, run):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch
    # Display in RAS so voxel-axis labels have consistent meaning; no interpolation.
    display = nib.as_closest_canonical(nib.Nifti1Image(labels, t1.affine))
    lab = np.asarray(display.dataobj)
    anatomy = nib.as_closest_canonical(t1)
    extent = np.argwhere((lab >= 1) & (lab <= 4))
    lo, hi = extent.min(0), extent.max(0)
    center = np.rint((lo + hi) / 2).astype(int)
    palette = ['black', '#00c9cf', '#ff9a32', '#c980ff', '#ed5f9c', '#5482ed']
    cmap = ListedColormap(palette)
    slices = [(2, int(k)) for k in np.linspace(lo[2], hi[2], 4)[1:3]]
    slices += [(1, int(center[1])), (0, int(center[0]))]
    fig, axs = plt.subplots(2, 4, figsize=(13, 7))
    for col, (axis, k) in enumerate(slices):
        selection = [slice(None)] * 3
        selection[axis] = k
        a = np.asarray(anatomy.dataobj[tuple(selection)], dtype=np.float32).T
        l = np.take(lab, k, axis=axis).T
        valid = a[(l > 0) & (l < 5)]
        vmax = float(np.percentile(valid, 99)) if valid.size else float(np.max(a))
        for row in range(2):
            ax = axs[row, col]
            ax.imshow(a, origin='lower', cmap='gray', vmin=0, vmax=vmax)
            if row:
                ax.imshow(np.ma.masked_equal(l, 0), origin='lower', cmap=cmap, vmin=0, vmax=5, alpha=.5, interpolation='nearest')
            axes = [x for x in range(3) if x != axis]
            ax.set_title(f'{"xyz"[axis]}={k}' + (' + labels' if row else ' T1'))
            ax.set_xlim(max(0, lo[axes[0]] - 10), min(lab.shape[axes[0]], hi[axes[0]] + 10))
            ax.set_ylim(max(0, lo[axes[1]] - 10), min(lab.shape[axes[1]], hi[axes[1]] + 10))
            ax.set_xlabel('voxel ' + 'xyz'[axes[0]] + ' increases ' + 'RAS'[axes[0]])
            ax.set_ylabel('voxel ' + 'xyz'[axes[1]] + ' increases ' + 'RAS'[axes[1]])
    fig.legend(handles=[Patch(color=palette[k], label=LABELS[k]) for k in range(1, 6)], loc='lower center', ncol=3)
    fig.suptitle('Experimental structural segmentation | historical rhesus T1 model | anatomical review required')
    fig.tight_layout(rect=(0, .08, 1, .95))
    fig.savefig(run / 'qc.png', dpi=120)
    plt.close(fig)


def finish(raw, staged, native, run, qc=True):
    labels = restore_to_native(validate_labels(nib.load(raw), staged), staged, native)
    save_labels(labels, native, run / 'segmentation_labels.nii.gz')
    groups = {LABELS[k] + '_mask': [k] for k in range(1, 6)}
    groups['gm_mask'] = [2, 3, 4]
    groups['tissue_union_mask'] = [1, 2, 3, 4]  # Deliberately NOT called a full brain/CSF mask.
    voxel_ml = abs(np.linalg.det(native.affine[:3, :3])) / 1000
    counts = {str(k): int(np.count_nonzero(labels == k)) for k in LABELS}
    for name, ids in groups.items():
        save_labels(np.isin(labels, ids), native, run / (name + '.nii.gz'))
    summary = {'space': 'original structural T1', 'shape': list(labels.shape),
               'label_definitions': LABELS, 'class_voxel_counts': counts,
               'class_volumes_ml': {str(k): round(counts[str(k)] * voxel_ml, 4) for k in LABELS},
               'gm_mask_labels': [2, 3, 4], 'csf_mask_created': False,
               'anatomical_qc': 'Pending expert review',
               'diffusion_registration': 'Not performed; these masks cannot replace diffusion-space maps directly'}
    write_json(run / 'summary.json', summary)
    if qc:
        make_qc(native, labels, run)
    return summary


def execute(cfg, check, qc=True):
    require_compute_job()
    root = Path(cfg['output_root'])
    root.mkdir(parents=True, exist_ok=True)
    run = root / datetime.now(timezone.utc).strftime('run_%Y%m%dT%H%M%S%fZ')
    run.mkdir()
    native = nib.load(cfg['t1'])
    manifest = {'status': 'running', 'config': cfg, 'preflight': check,
                'input_sha256': sha256(cfg['t1']), 'pipeline_sha256': sha256(__file__),
                'packages': {k: importlib.metadata.version(k) for k in ['numpy', 'nibabel']},
                'python': platform.python_version(), 'host_architecture': platform.machine(),
                'started_utc': datetime.now(timezone.utc).isoformat()}
    write_json(run / 'run.json', manifest)
    print(f'Run directory: {run}', flush=True)
    try:
        (run / 'input').mkdir()
        staged_path = run / 'input/T1_RAS.nii.gz'
        # A physical copy is necessary: the upstream executable writes beside its input.
        staged = nib.as_closest_canonical(native)
        nib.save(staged, staged_path)
        staged = nib.load(staged_path)
        manifest['command'] = build_command(cfg, staged_path)
        write_json(run / 'run.json', manifest)
        run_backend(manifest['command'], run, cfg)
        raw = Path(str(staged_path) + '.seg.nii.gz')
        if not raw.is_file():
            raise RuntimeError('Backend did not produce .seg.nii.gz (it may return 0 despite an error); see backend.log')
        summary = finish(raw, staged, native, run, qc)
        if sha256(cfg['t1']) != manifest['input_sha256']:
            raise RuntimeError('Source input changed during the run')
        manifest.update(status='complete', summary=summary)
    except BaseException as error:
        manifest.update(status='failed', error=str(error))
        raise
    finally:
        manifest['finished_utc'] = datetime.now(timezone.utc).isoformat()
        write_json(run / 'run.json', manifest)
    print(f'Complete: {run / "segmentation_labels.nii.gz"}', flush=True)
    return run


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config', type=Path, default=HERE / 'mono.local.json')
    p.add_argument('--t1', type=Path, help='Override T1 for another subject')
    p.add_argument('--output-root', type=Path)
    p.add_argument('--run', action='store_true', help='Execute; otherwise print preflight only')
    p.add_argument('--no-qc', action='store_true', help='Skip optional matplotlib preview')
    args = p.parse_args(argv)
    try:
        if args.run:
            require_compute_job()
        cfg = load_config(args.config)
        for key in ['t1', 'output_root']:
            if getattr(args, key):
                cfg[key] = str(getattr(args, key).expanduser().resolve())
        check = plan(cfg)
        print(json.dumps(check, indent=2), flush=True)
        if not check['ready']:
            return 2
        if args.run:
            execute(cfg, check, not args.no_qc)
        return 0
    except (ValueError, RuntimeError, OSError, KeyError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
