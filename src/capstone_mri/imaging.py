"""Explicit world/grid geometry. Never registers or resamples images."""
import numpy as np
import nibabel as nib

MAX_VOXELS = 16_000_000


def reference_image(path):
    im = nib.load(str(path))
    if len(im.shape) != 3 or np.prod(im.shape) > MAX_VOXELS:
        raise ValueError('Reference must be 3D and at most 16 million voxels')
    if not np.isfinite(im.affine).all() or abs(np.linalg.det(im.affine[:3, :3])) < 1e-12:
        raise ValueError('Invalid reference affine')
    return im


def same_grid(a, b):
    return a.shape == b.shape and np.allclose(a.affine, b.affine, rtol=0, atol=1e-5)


def region_mask(spec, reference):
    im = reference_image(spec['path'])
    if not same_grid(im, reference):
        raise ValueError('Region grid/affine differs from reference; register externally first')
    data = np.asarray(im.dataobj, dtype=np.float32)
    if not np.isfinite(data).all():
        raise ValueError('Region has nonfinite values')
    if 'labels' in spec:
        if not np.equal(data, np.floor(data)).all() or not spec['labels']:
            raise ValueError('Atlas must contain integer labels; select at least one label')
        mask = np.isin(data, spec['labels'])
    elif 'threshold' in spec:
        t = float(spec['threshold'])
        if not 0 <= t <= 1 or np.any((data < 0) | (data > 1)):
            raise ValueError('Probability masks and thresholds must be in [0,1]')
        mask = data >= t
    else:
        if not np.isin(data, [0, 1]).all():
            raise ValueError('Nonbinary masks require atlas labels or an explicit probability threshold')
        mask = data > 0
    if not mask.any():
        raise ValueError('Selected region is empty')
    return mask


def voxel_points(points, inverse):
    return nib.affines.apply_affine(inverse, points)


def cell(p):
    # Integer voxel centres, half-open cells [i-.5, i+.5).
    return np.floor(np.asarray(p) + .5).astype(np.int64)


def visited_voxels(voxels):
    """Exact segment traversal; handles sparse sampling and boundary endpoints."""
    found = {tuple(cell(p)) for p in voxels}
    for a, b in zip(voxels[:-1], voxels[1:]):
        delta = b - a
        ts = [0., 1.]
        for axis in range(3):
            if abs(delta[axis]) < 1e-14:
                continue
            lo, hi = sorted((a[axis], b[axis]))
            boundaries = np.arange(np.floor(lo + .5) + .5, hi, 1.)
            ts.extend(((boundaries - a[axis]) / delta[axis]).tolist())
        ts = np.unique(np.clip(ts, 0, 1))
        for t in (ts[:-1] + ts[1:]) / 2:
            found.add(tuple(cell(a + t * delta)))
    return np.asarray(sorted(found), dtype=np.int64)
