"""Pure selection predicates shared by web jobs and command-line operations."""
import numpy as np
from ..imaging import voxel_points, cell, visited_voxels


def select_streamlines(points, inverse, shape, masks, rules):
    """Return (selected, rejection reason, length, tortuosity, visited cells)."""
    p = np.asarray(points)
    if p.ndim != 2 or p.shape[1:] != (3,) or len(p) < 2 or not np.isfinite(p).all():
        return False, 'invalid_coordinates', None, None, None
    v = voxel_points(p, inverse)
    if np.any(v < -.5) or np.any(v >= np.asarray(shape) - .5):
        return False, 'outside_reference', None, None, None
    length = float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum())
    distance = float(np.linalg.norm(p[-1] - p[0]))
    tort = length / distance if distance > 1e-8 else None
    cells = visited_voxels(v)
    hits = {name: bool(mask[tuple(cells.T)].any()) for name, mask in masks.items()}
    pair = rules.get('pair')
    if pair:
        a, b = pair
        if rules.get('mode', 'endpoints') == 'through':
            ok = hits[a] and hits[b]
        else:
            e0, e1 = tuple(cell(v[0])), tuple(cell(v[-1]))
            ok = (masks[a][e0] and masks[b][e1]) or (masks[b][e0] and masks[a][e1])
        if not ok:
            return False, 'pair', length, tort, cells
    if any(not hits[n] for n in rules.get('include', [])):
        return False, 'required_region', length, tort, cells
    if any(hits[n] for n in rules.get('exclude', [])):
        return False, 'excluded_region', length, tort, cells
    for name, value in [('length', length), ('tortuosity', tort)]:
        lower, upper = rules.get('min_' + name), rules.get('max_' + name)
        if (lower is not None or upper is not None) and (value is None or (lower is not None and value < lower) or (upper is not None and value > upper)):
            return False, name, length, tort, cells
    return True, 'retained', length, tort, cells
