"""Versioned JSON recipe validation, without importing MRI or GUI libraries."""
import copy
import json
import math
from pathlib import Path


def resolve_recipe(value, base):
    if not isinstance(value, dict):
        raise ValueError('Recipe must be a JSON object')
    r = copy.deepcopy(value)
    if r.get('version') != 1:
        raise ValueError('Recipe version must be 1')
    if not str(r.get('space', '')).strip() or r.get('alignment_confirmed') is not True:
        raise ValueError('Name the anatomical space and confirm input alignment')
    for key in ('tractogram', 'reference'):
        if not r.get(key):
            raise ValueError('Missing ' + key)
        r[key] = str((Path(base) / r[key]).expanduser().resolve())
    if r.get('brain_mask'):
        r['brain_mask'] = str((Path(base) / r['brain_mask']).expanduser().resolve())
    regions = r.setdefault('regions', {})
    if len(regions) > 16:
        raise ValueError('At most 16 active regions are supported')
    if not isinstance(regions, dict):
        raise ValueError('Regions must be a named object')
    for name, spec in regions.items():
        if not name or not isinstance(spec, dict) or not spec.get('path'):
            raise ValueError('Each region needs a name and path')
        spec['path'] = str((Path(base) / spec['path']).expanduser().resolve())
        if 'labels' in spec and ('threshold' in spec or not isinstance(spec['labels'], list) or any(type(x) is not int or x <= 0 for x in spec['labels'])):
            raise ValueError('Use positive integer atlas labels or a threshold, not both')
    rules = r.setdefault('selection', {})
    if not isinstance(rules, dict):
        raise ValueError('Selection must be an object')
    allowed = {'pair', 'mode', 'include', 'exclude', 'min_length', 'max_length', 'min_tortuosity', 'max_tortuosity'}
    if set(rules) - allowed:
        raise ValueError('Unknown selection rule')
    if rules.get('mode', 'endpoints') not in ('endpoints', 'through'):
        raise ValueError('Mode must be endpoints or through')
    pair = rules.get('pair', [])
    if pair and (len(pair) != 2 or pair[0] == pair[1]):
        raise ValueError('Pair must name two distinct regions')
    names = list(pair) + list(rules.get('include', [])) + list(rules.get('exclude', []))
    if any(n not in regions for n in names):
        raise ValueError('Selection refers to an undefined region')
    for metric in ('length', 'tortuosity'):
        lo, hi = rules.get('min_' + metric), rules.get('max_' + metric)
        for v in (lo, hi):
            if v is not None and (not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0):
                raise ValueError('Filter bounds must be finite and nonnegative')
        if lo is not None and hi is not None and lo > hi:
            raise ValueError('Minimum exceeds maximum')
    preview = r.setdefault('preview', {})
    preview['sample_size'] = int(preview.get('sample_size', 2000))
    preview['seed'] = int(preview.get('seed', 0))
    if not 1 <= preview['sample_size'] <= 2000 or preview['seed'] < 0:
        raise ValueError('Preview size must be 1–2000 and seed nonnegative')
    return r


def load_recipe(path):
    p = Path(path).resolve()
    return resolve_recipe(json.loads(p.read_text()), p.parent)
