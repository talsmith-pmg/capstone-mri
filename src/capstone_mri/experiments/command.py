"""Lightweight CLI planning; imports scientific execution only when requested."""
import json
from pathlib import Path
import shutil
import uuid
from .recipes import load_recipe, resolve_recipe
from ..paths import outputs_dir


def command(args):
    if args.operation == 'compare':
        payload = {'run_a': str(args.run_a.resolve()), 'run_b': str(args.run_b.resolve())}
    elif args.recipe:
        if any(getattr(args, key) for key in ('tractogram', 'reference', 'atlas', 'include_mask', 'exclude_mask')):
            raise ValueError('Use a recipe or individual input flags, not both')
        payload = load_recipe(args.recipe)
    else:
        if not args.tractogram or not args.reference:
            raise ValueError('Supply --recipe or both --tractogram and --reference')
        regions = {}
        selection = {'mode': args.mode, 'include': [], 'exclude': []}
        if args.region_a is not None or args.region_b is not None:
            if not args.atlas or args.region_a is None or args.region_b is None:
                raise ValueError('An atlas and both region IDs are required for a pair')
            regions = {'A': {'path': str(args.atlas), 'labels': [args.region_a]}, 'B': {'path': str(args.atlas), 'labels': [args.region_b]}}
            selection['pair'] = ['A', 'B']
        for kind, files in [('include', args.include_mask), ('exclude', args.exclude_mask)]:
            for i, f in enumerate(files):
                name = f'{kind}_{i}'
                regions[name] = {'path': str(f)}
                selection[kind].append(name)
        for name in ('min_length', 'max_length', 'min_tortuosity', 'max_tortuosity'):
            if getattr(args, name) is not None:
                selection[name] = getattr(args, name)
        payload = resolve_recipe({'version': 1, 'name': 'CLI selection', 'tractogram': str(args.tractogram),
                                  'reference': str(args.reference), 'space': args.space,
                                  'alignment_confirmed': args.confirm_alignment, 'regions': regions,
                                  'selection': selection, 'density': args.density}, Path.cwd())
    print(json.dumps({'mode': 'execute' if args.execute else 'plan only', 'operation': args.operation, 'inputs': payload}, indent=2))
    if not args.execute:
        return 0
    from .engine import atomic_json, Control, execute, compare
    folder = outputs_dir() / 'experiments' / str(uuid.uuid4())
    folder.mkdir(parents=True)
    atomic_json(folder / 'status.json', {'status': 'running', 'kind': args.operation})
    atomic_json(folder / 'request.json', {'kind': args.operation, 'payload': payload})
    try:
        result = execute(payload, folder) if args.operation == 'select' else compare(args.run_a, args.run_b, Control(folder))
        if args.operation == 'select' and args.output:
            target = args.output.expanduser().resolve()
            if not target.is_relative_to(outputs_dir()) or target.exists():
                raise ValueError('Export must be a new file inside outputs')
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(folder / 'selected.trk', target)
        atomic_json(folder / 'result.json', result)
        atomic_json(folder / 'status.json', {'status': 'complete', 'kind': args.operation})
    except Exception as e:
        atomic_json(folder / 'status.json', {'status': 'failed', 'error': str(e)})
        raise ValueError(str(e)) from e
    print(str(folder))
    return 0
