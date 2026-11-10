"""CLI adapter with plan-only defaults and no scientific imports."""
import json
from pathlib import Path
from capstone_mri.runtime import require_compute_job
from .config import load_config


def command(args):
    cfg = load_config(args.config)
    if args.operation == 'track':
        selected = []
    elif args.subject:
        selected = [s for s in cfg['subjects'] if s['id']==args.subject]
        if not selected: raise ValueError('Unknown subject: '+args.subject)
    elif args.index is not None:
        if not 0 <= args.index < len(cfg['subjects']): raise ValueError('Subject index out of range')
        selected = [cfg['subjects'][args.index]]
    else:
        selected = cfg['subjects']
    plan = dict(mode='execute' if args.execute else 'plan only',operation=args.operation,
        subjects=[s['id'] for s in selected], configuration=cfg,
        stages=['segmentation','AFNI 3dedge3 on segmentation labels','AFNI 3dedge3 on T1 intensities','WM/GM edge refinement','ANTs registration + QC','review policy','full-seed PFT tractography','ZIP'],
        review_policy=cfg['review_policy'],
        limitations=['Historical rhesus T1 model; Linux inference remains experimental',
            'T2 is companion input only; no T2 inference or RUMBA fitting',
            'Requires sampled fODF, ordered voxel-space sphere vertices and diffusion-space structural/reference images',
            'Fixed historical tracking settings include maxlen=200 at step_size=0.2 mm; long bundles are not guaranteed'])
    if args.operation == 'track': plan['prepared_run']=str(Path(args.run).expanduser().resolve())
    print(json.dumps(plan,indent=2),flush=True)
    if not args.execute: return 0
    require_compute_job()
    from . import workflow
    if args.operation == 'track':
        workflow.track(cfg,args.run,args.review)
    else:
        for subject in selected:
            run = workflow.prepare(cfg,subject)
            if args.operation == 'run' and cfg['review_policy'] == 'automatic_experimental':
                workflow.track(cfg,run)
            print(json.dumps({'subject':subject['id'],'run':str(run),
                'status':json.loads((run/'run.json').read_text())['status']}),flush=True)
    return 0
