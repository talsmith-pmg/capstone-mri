"""Isolated application jobs. No whole-brain generation or segmentation."""
import json
import sys
from pathlib import Path
from ..experiments.engine import Control, Cancelled, atomic_json, execute, validate, compare


def work(directory, budget):
    p = Path(directory)
    request = json.loads((p / 'request.json').read_text())
    control = Control(p, budget)
    kind, data = request['kind'], request['payload']
    try:
        if kind == 'validate':
            result = validate(data, control)
        elif kind == 'select':
            result = execute(data, p, control)
        elif kind == 'preview':
            from .preview import render
            result = render(data['recipe'], data.get('camera', {}), p, control)
        elif kind == 'compare':
            result = compare(p.parent / data['run_a'], p.parent / data['run_b'], control)
        else:
            raise ValueError('Unknown operation')
        control.check('Completed')
        atomic_json(p / 'result.json', result)
        atomic_json(p / 'status.json', {'status': 'complete', 'kind': kind})
    except Cancelled as e:
        atomic_json(p / 'status.json', {'status': 'cancelled', 'kind': kind, 'error': str(e)})
    except Exception as e:
        import traceback
        traceback.print_exc()
        atomic_json(p / 'status.json', {'status': 'failed', 'kind': kind, 'error': str(e)})
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(work(sys.argv[1], int(sys.argv[2])))
