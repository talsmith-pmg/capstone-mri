"""Standard-library configuration contracts; never opens MRI volumes."""
import hashlib
import json
import math
from pathlib import Path
import re


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def fingerprint(cfg):
    return hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()


def load_config(path):
    path = Path(path).expanduser().resolve()
    cfg = json.loads(path.read_text())
    if cfg.get('schema_version') != 1:
        raise ValueError('Expected pipeline schema_version 1')
    def resolve(value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError('File paths must be nonempty strings')
        p = Path(value).expanduser()
        return str((path.parent / p).resolve() if not p.is_absolute() else p.resolve())
    cfg['output_root'] = resolve(cfg.get('output_root', '../../outputs/pipeline'))
    cfg.setdefault('review_policy', 'manual')
    if cfg['review_policy'] not in ['manual', 'automatic_experimental']:
        raise ValueError('review_policy must be manual or automatic_experimental')
    subjects = cfg.get('subjects')
    if not isinstance(subjects, list) or not subjects:
        raise ValueError('Provide at least one subject')
    names = set()
    for s in subjects:
        sid = s.get('id','')
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', sid) or sid in names:
            raise ValueError('Subject IDs must be unique safe names (letters, digits, hyphen, underscore)')
        names.add(sid)
        if not s.get('t1'):
            raise ValueError(f'{sid}: T1 is required; T2-only inference is deferred. T2 is optional companion data.')
        for key in ['t1','t2']:
            if s.get(key): s[key] = resolve(s[key])
        r = s.get('rumba', {})
        for key in ['fodf', 'reference', 'vertices']:
            if not r.get(key):
                raise ValueError(f'{sid}: rumba.{key} is required (sampled fODF, 3D diffusion reference, ordered sphere vertices)')
            r[key] = resolve(r[key])
        if r.get('sphere_type') not in ['hemisphere','sphere']:
            raise ValueError('Declare rumba.sphere_type as hemisphere or sphere')
        if r.get('coordinate_frame') != 'voxel' or not str(r.get('ordering_evidence', '')).strip():
            raise ValueError('RUMBA vertices must be in voxel coordinates with documented ordering_evidence')
        seg = s.get('segmentation', {})
        if seg.get('mode') == 'provided':
            seg['labels'] = resolve(seg.get('labels'))
        elif seg.get('mode') == 'unet':
            seg['config'] = resolve(seg.get('config'))
        else:
            raise ValueError('segmentation.mode must be unet or provided')
        reg = s.get('registration', {})
        if not reg.get('target_t1'):
            raise ValueError('registration.target_t1 is required: a structural T1 in the final diffusion grid. fODF alone cannot supply this.')
        reg['target_t1'] = resolve(reg['target_t1'])
        reg.setdefault('threads', 2)
        if type(reg['threads']) is not int or not 1 <= reg['threads'] <= 32:
            raise ValueError('registration.threads must be an integer in [1,32]')
        edge = s.setdefault('edge_refinement', {})
        edge.setdefault('band_mm', 1.0)
        edge.setdefault('iterations', 50)
        if type(edge['band_mm']) not in (int,float) or not math.isfinite(edge['band_mm']) or not 0 < edge['band_mm'] <= 2:
            raise ValueError('edge band_mm must be in (0,2]')
        if type(edge['iterations']) is not int or not 1 <= edge['iterations'] <= 50:
            raise ValueError('edge iterations must be an integer in [1,50]')
        tr = s.setdefault('tracking', {})
        tr.setdefault('seed_stride', 1)
        tr.setdefault('max_seeds', None)
        if type(tr['seed_stride']) is not int or tr['seed_stride'] < 1 or (tr['max_seeds'] is not None and (type(tr['max_seeds']) is not int or tr['max_seeds'] < 1)):
            raise ValueError('tracking stride and optional max_seeds must be positive integers')
        for key in ['left_atlas', 'right_atlas']:
            if tr.get(key): tr[key] = resolve(tr[key])
    return cfg


def input_paths(subject):
    paths = {k:subject[k] for k in ['t1','t2'] if subject.get(k)}
    paths.update({'rumba_'+k:v for k,v in subject['rumba'].items() if k in ['fodf','reference','vertices']})
    paths['registration_target_t1'] = subject['registration']['target_t1']
    seg = subject['segmentation']
    paths['segmentation_'+('labels' if seg['mode']=='provided' else 'config')] = seg['labels' if seg['mode']=='provided' else 'config']
    for key in ['left_atlas','right_atlas']:
        if subject['tracking'].get(key): paths[key] = subject['tracking'][key]
    return paths
