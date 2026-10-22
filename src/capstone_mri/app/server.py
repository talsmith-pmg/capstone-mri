"""Loopback-only same-origin application with root-confined file access."""
from contextlib import asynccontextmanager
import json
from pathlib import Path
import secrets
from urllib.parse import urlsplit
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse, Response
from ..paths import inputs_dir, outputs_dir
from ..experiments.recipes import resolve_recipe
from .jobs import Jobs

STATIC = Path(__file__).parent / 'static'
ARTIFACTS = {'selected.trk', 'source_ids.bin', 'recipe.json', 'summary.json', 'summary.csv', 'result.json',
             'density.nii.gz', 'density_normalized.nii.gz', 'preview.png', 'worker.log'}


def create_app(input_root=None, output_root=None, budget=2 * 1024**3):
    roots = {'inputs': Path(input_root or inputs_dir()).resolve(), 'outputs': Path(output_root or outputs_dir()).resolve()}
    jobs = Jobs(roots['outputs'] / 'experiments', budget)
    token = secrets.token_urlsafe(32)

    @asynccontextmanager
    async def lifespan(app):
        yield
        jobs.close()

    app = FastAPI(lifespan=lifespan)
    app.state.jobs = jobs
    app.state.token = token

    def safe(path):
        p = Path(path).expanduser().resolve()
        if not any(p.is_relative_to(root) for root in roots.values()):
            raise ValueError('Path is outside configured input/output roots')
        return p

    def recipe(value):
        r = resolve_recipe(value, roots['inputs'].parent)
        for p in [r['tractogram'], r['reference']] + ([r['brain_mask']] if r.get('brain_mask') else []) + [v['path'] for v in r['regions'].values()]:
            if not safe(p).is_file():
                raise ValueError('Input file does not exist: ' + str(p))
        return r

    @app.middleware('http')
    async def security(request: Request, call_next):
        host = request.headers.get('host', '')
        if urlsplit('http://' + host).hostname not in ('127.0.0.1', 'localhost', 'testserver'):
            return JSONResponse({'detail': 'Invalid host'}, status_code=403)
        origin = request.headers.get('origin')
        if origin and origin != 'http://' + host:
            return JSONResponse({'detail': 'Cross-origin request refused'}, status_code=403)
        if request.method not in ('GET', 'HEAD'):
            if not secrets.compare_digest(request.headers.get('x-session-token', ''), token):
                return JSONResponse({'detail': 'Invalid session token'}, status_code=403)
            if int(request.headers.get('content-length', '0')) > 1024 * 1024:
                return JSONResponse({'detail': 'Request too large'}, status_code=413)
        response = await call_next(request)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Content-Security-Policy'] = "default-src 'self'; img-src 'self' blob:; script-src 'self'; style-src 'self'; object-src 'none'; frame-ancestors 'none'"
        return response

    @app.exception_handler(KeyError)
    @app.exception_handler(TypeError)
    @app.exception_handler(OSError)
    @app.exception_handler(ValueError)
    async def bad_request(request, error):
        return JSONResponse({'detail': str(error)}, status_code=400)

    @app.get('/', response_class=HTMLResponse)
    def index():
        return (STATIC / 'index.html').read_text().replace('__TOKEN__', token)

    @app.get('/favicon.ico')
    def favicon():
        return Response(status_code=204)

    @app.get('/static/{name}')
    def static(name: str):
        if name not in ('app.js', 'style.css'):
            raise HTTPException(404)
        return FileResponse(STATIC / name)

    @app.get('/api/browse')
    def browse(path: str = ''):
        if not path:
            return {'path': '', 'entries': [{'name': k, 'path': str(p), 'directory': True} for k, p in roots.items()]}
        p = safe(path)
        if not p.is_dir():
            raise ValueError('Choose a directory')
        entries = []
        for f in sorted(p.iterdir(), key=lambda q: (not q.is_dir(), q.name.lower())):
            try:
                safe(f)
            except ValueError:
                continue
            if not f.name.startswith('.') and (f.is_dir() or f.name.endswith(('.trk', '.tck', '.nii', '.nii.gz', '.json'))):
                entries.append({'name': f.name, 'path': str(f), 'directory': f.is_dir()})
        return {'path': str(p), 'entries': entries}

    @app.post('/api/jobs/{kind}')
    async def start(kind: str, request: Request):
        data = await request.json()
        if kind in ('validate', 'select'):
            data = recipe(data)
        elif kind == 'preview':
            data['recipe'] = recipe(data['recipe'])
            if not isinstance(data.get('camera', {}), dict):
                raise ValueError('Camera must be an object')
        elif kind == 'compare':
            for key in ('run_a', 'run_b'):
                jobs.folder(data[key])
        else:
            raise ValueError('Unknown job kind')
        return jobs.start(kind, data)

    @app.get('/api/jobs/{job_id}')
    def status(job_id: str):
        return jobs.status(job_id)

    @app.post('/api/jobs/{job_id}/cancel')
    def cancel(job_id: str):
        return jobs.cancel(job_id)

    @app.get('/api/runs')
    def runs():
        result = []
        for p in sorted(jobs.root.glob('*/status.json'), key=lambda f: f.stat().st_mtime, reverse=True):
            s = jobs.status(p.parent.name)
            req = json.loads((p.parent / 'request.json').read_text())
            s['kind'] = req['kind']
            payload = req['payload']
            s['name'] = payload.get('name', payload.get('recipe', {}).get('name', req['kind']))
            s['artifacts'] = sorted(f.name for f in p.parent.iterdir() if f.name in ARTIFACTS) if s['status'] == 'complete' else ['worker.log']
            result.append(s)
        return result

    @app.get('/api/runs/{job_id}/preview-recipe')
    def result_preview_recipe(job_id: str):
        p = jobs.folder(job_id)
        req = json.loads((p / 'request.json').read_text())
        if jobs.status(job_id)['status'] != 'complete' or req['kind'] != 'select':
            raise ValueError('Preview requires a completed selection')
        if not (p / 'selected.trk').is_file():
            raise ValueError('Selected tractogram is missing')
        value = json.loads((p / 'recipe.json').read_text())
        # Resolve from the registered run, including older snapshots without
        # output_dir. Never trust a recipe to choose an arbitrary result file.
        value['tractogram'] = str(p / 'selected.trk')
        value['selection'] = {}
        return value

    @app.get('/api/artifacts/{job_id}/{name}')
    def artifact(job_id: str, name: str, download: bool = False):
        if name not in ARTIFACTS:
            raise HTTPException(404)
        p = jobs.folder(job_id)
        if jobs.status(job_id)['status'] != 'complete' and name != 'worker.log':
            raise ValueError('Run is not complete')
        f = p / name
        if not f.is_file():
            raise HTTPException(404)
        return FileResponse(f, filename=f.name if download else None)

    @app.post('/api/recipes')
    async def save_recipe(request: Request):
        import uuid
        value = recipe(await request.json())
        folder = safe(roots['inputs'] / 'recipes')
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / (str(uuid.uuid4()) + '.json')
        target.write_text(json.dumps(value, indent=2))
        return {'path': str(target)}

    @app.get('/api/recipe')
    def get_recipe(path: str):
        p = safe(path)
        return resolve_recipe(json.loads(p.read_text()), p.parent)

    @app.post('/api/reveal/{job_id}')
    def reveal(job_id: str):
        import subprocess
        import sys
        if sys.platform != 'darwin':
            raise ValueError('Show in Finder is available on macOS only')
        p = jobs.folder(job_id)
        if jobs.status(job_id)['status'] != 'complete':
            raise ValueError('Run is not complete')
        subprocess.Popen(['open', '-R', str(p / 'selected.trk' if (p / 'selected.trk').exists() else p)])
        return {'revealed': True}

    return app


def serve(port=8765):
    import uvicorn
    uvicorn.run(create_app(), host='127.0.0.1', port=port, log_level='info')
