"""Streaming experiment execution and deterministic preview sampling."""
import hashlib
import json
import platform
import time
from collections import Counter
from pathlib import Path
import numpy as np
import nibabel as nib
from ..imaging import reference_image, region_mask
from ..tractography.io import load_tracks, write_tracks, world_items
from ..tractography.selection import select_streamlines


class Cancelled(RuntimeError):
    pass


class Control:
    def __init__(self, directory=None, budget=2 * 1024**3):
        self.directory = Path(directory) if directory else None
        self.budget = budget
        self.last = 0

    def check(self, stage='', count=0):
        if self.directory and (self.directory / 'cancel').exists():
            raise Cancelled('Cancelled by user')
        now = time.monotonic()
        if now - self.last < .15:
            return
        self.last = now
        import psutil
        me = psutil.Process()
        rss = me.memory_info().rss
        parent = me.parent()
        if self.directory and parent:
            rss += parent.memory_info().rss
        if rss > self.budget:
            raise MemoryError('Application memory budget exceeded; reduce active inputs')
        if self.directory:
            atomic_json(self.directory / 'progress.json', {'stage': stage, 'examined': count, 'rss_bytes': rss})


def atomic_json(path, value):
    p = Path(path)
    tmp = p.with_suffix(p.suffix + '.tmp')
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False))
    tmp.replace(p)


def fingerprint(path, control):
    h = hashlib.sha256()
    p = Path(path)
    before = p.stat()
    with p.open('rb') as f:
        while block := f.read(1024 * 1024):
            control.check('Fingerprinting ' + p.name)
            h.update(block)
    after = p.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError('Input changed while being read')
    return {'path': str(p), 'size': after.st_size, 'mtime_ns': after.st_mtime_ns, 'sha256': h.hexdigest()}


def prepare(recipe, control):
    control.check('Validating inputs')
    ref = reference_image(recipe['reference'])
    masks = {}
    for name, spec in recipe['regions'].items():
        control.check('Loading region ' + name)
        masks[name] = region_mask(spec, ref)
    if recipe.get('brain_mask'):
        region_mask({'path': recipe['brain_mask']}, ref)
    tracks = load_tracks(recipe['tractogram'], ref)
    return ref, masks, tracks


def validate(recipe, control=None):
    ref, masks, _ = prepare(recipe, control or Control())
    return {'valid': True, 'shape': list(ref.shape), 'regions': {k: int(v.sum()) for k, v in masks.items()},
            'notice': 'Headers cannot prove anatomical alignment. Review preview overlays.'}


class Distribution:
    def __init__(self, upper):
        self.edges = np.linspace(0, upper, 51)
        self.bins = np.zeros(50, dtype=np.int64)
        self.n = 0
        self.total = 0.
        self.minimum = None
        self.maximum = None
        self.overflow = 0

    def add(self, value):
        if value is None:
            return
        self.n += 1
        self.total += value
        self.minimum = value if self.minimum is None else min(self.minimum, value)
        self.maximum = value if self.maximum is None else max(self.maximum, value)
        if value > self.edges[-1]:
            self.overflow += 1
        else:
            self.bins[min(49, int(np.searchsorted(self.edges, value, side='right') - 1))] += 1

    def result(self):
        return {'count': self.n, 'mean': self.total / self.n if self.n else None, 'min': self.minimum,
                'max': self.maximum, 'bin_edges': self.edges.tolist(), 'counts': self.bins.tolist(), 'above_range': self.overflow}


def execute(recipe, directory, control=None):
    run = Path(directory)
    run.mkdir(parents=True, exist_ok=True)
    control = control or Control(run)
    ref, masks, tracks = prepare(recipe, control)
    recipe = dict(recipe, output_dir=str(run.resolve()))
    atomic_json(run / 'recipe.json', recipe)
    unique_paths = {recipe['tractogram'], recipe['reference']} | {v['path'] for v in recipe['regions'].values()}
    if recipe.get('brain_mask'):
        unique_paths.add(recipe['brain_mask'])
    fingerprints = {p: fingerprint(p, control) for p in sorted(unique_paths)}
    counts = Counter(examined=0, retained=0, invalid=0, rejected=0)
    lengths, torts = Distribution(500), Distribution(10)
    density = np.zeros(ref.shape, dtype=np.uint32)
    inverse = np.linalg.inv(ref.affine)
    trk_temp = run / 'selected.partial.trk'
    ids_temp = run / 'source_ids.partial.bin'
    def generate():
        for i, item in enumerate(world_items(tracks)):
            control.check('Selecting streamlines', i)
            ok, reason, length, tort, cells = select_streamlines(item.streamline, inverse, ref.shape, masks, recipe['selection'])
            counts['examined'] += 1
            counts[reason] += 1
            if not ok:
                counts['invalid' if reason in ('invalid_coordinates', 'outside_reference') else 'rejected'] += 1
            if ok:
                ids_file.write(np.asarray([i], dtype='<u8').tobytes())
                lengths.add(length)
                torts.add(tort)
                density[tuple(cells.T)] += 1
                yield item
    with ids_temp.open('wb') as ids_file:
        write_tracks(trk_temp, generate, ref)
    control.check('Finalizing')
    for path, fp in fingerprints.items():
        stat = Path(path).stat()
        if (stat.st_size, stat.st_mtime_ns) != (fp['size'], fp['mtime_ns']):
            raise ValueError('Input changed during execution')
    if counts['examined'] == counts['invalid_coordinates'] + counts['outside_reference']:
        raise ValueError('Input contains no valid streamlines')
    np.save(run / 'occupancy.npy', density > 0)
    if recipe.get('density', False):
        nib.save(nib.Nifti1Image(density, ref.affine), run / 'density.nii.gz')
        normalized = density.astype(np.float32) / max(1, counts['retained'])
        nib.save(nib.Nifti1Image(normalized, ref.affine), run / 'density_normalized.nii.gz')
    summary = {'counts': dict(counts), 'retained_percentage': 100 * counts['retained'] / max(1, counts['examined']),
               'length_mm': lengths.result(), 'tortuosity': torts.result(), 'space': recipe['space'],
               'reference': {'shape': list(ref.shape), 'affine': ref.affine.tolist()}, 'fingerprints': fingerprints,
               'source_sha256': fingerprints[recipe['tractogram']]['sha256'],
               'versions': {'python': platform.python_version(), 'numpy': np.__version__, 'nibabel': nib.__version__}}
    atomic_json(run / 'summary.json', summary)
    (run / 'summary.csv').write_text('metric,value\n' + '\n'.join(f'{k},{v}' for k, v in counts.items()) + '\n')
    trk_temp.replace(run / 'selected.trk')
    ids_temp.replace(run / 'source_ids.bin')
    return summary


def sample(recipe, root, control):
    cache = Path(root) / 'sample-cache'
    cache.mkdir(exist_ok=True)
    fp = fingerprint(recipe['tractogram'], control)
    key = hashlib.sha256(json.dumps([fp, {k: recipe['preview'][k] for k in ('sample_size', 'seed')}], sort_keys=True).encode()).hexdigest()
    target = cache / (key + '.npz')
    if target.exists():
        with np.load(target) as z:
            points, offsets = z['points'], z['offsets']
        return [points[a:b] for a, b in zip(offsets[:-1], offsets[1:])]
    ref = reference_image(recipe['reference'])
    tracks = load_tracks(recipe['tractogram'], ref)
    rng = np.random.default_rng(recipe['preview']['seed'])
    result = []
    for i, line in enumerate(tracks.streamlines):
        control.check('Sampling preview', i)
        if i < recipe['preview']['sample_size']:
            result.append(np.asarray(line, dtype=np.float32).copy())
        else:
            j = rng.integers(0, i + 1)
            if j < len(result):
                result[j] = np.asarray(line, dtype=np.float32).copy()
    offsets = np.r_[0, np.cumsum([len(s) for s in result])]
    temporary = cache / (key + '.partial.npz')
    np.savez(temporary, points=np.concatenate(result) if result else np.zeros((0, 3)), offsets=offsets)
    temporary.replace(target)
    # Only retain the active source sample.
    for p in cache.glob('*.npz'):
        if p != target:
            p.unlink(missing_ok=True)
    return result


def compare(a, b, control=None):
    control = control or Control()
    a, b = Path(a), Path(b)
    for run in (a, b):
        if json.loads((run / 'status.json').read_text())['status'] != 'complete':
            raise ValueError('Compare completed selection runs only')
    sa, sb = [json.loads((p / 'summary.json').read_text()) for p in (a, b)]
    if sa['space'] != sb['space'] or sa['reference']['shape'] != sb['reference']['shape'] or not np.allclose(sa['reference']['affine'], sb['reference']['affine'], rtol=0, atol=1e-5):
        raise ValueError('Comparisons require matching grids and declared anatomical space')
    control.check('Comparing spatial occupancy')
    oa, ob = [np.load(p / 'occupancy.npy', mmap_mode='r') for p in (a, b)]
    denominator = int(oa.sum() + ob.sum())
    result = {'run_a': a.name, 'run_b': b.name, 'occupancy_dice': float(2 * np.count_nonzero(oa & ob) / denominator) if denominator else None,
              'a': {k: sa[k] for k in ('counts', 'length_mm', 'tortuosity')},
              'b': {k: sb[k] for k in ('counts', 'length_mm', 'tortuosity')}, 'same_source': sa['source_sha256'] == sb['source_sha256']}
    if result['same_source']:
        control.check('Comparing source IDs')
        ia, ib = [np.fromfile(p / 'source_ids.bin', dtype='<u8') for p in (a, b)]
        shared = len(np.intersect1d(ia, ib, assume_unique=True))
        union = len(ia) + len(ib) - shared
        result.update(shared=shared, unique_a=len(ia) - shared, unique_b=len(ib) - shared, jaccard=shared / union if union else None)
    return result
