"""End-to-end orchestration; every data-processing entry point is Slurm guarded."""
from datetime import datetime, timezone
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import sys
import zipfile
from argparse import Namespace
from capstone_mri.runtime import require_compute_job
from capstone_mri.paths import outputs_dir
from .config import fingerprint, input_paths, sha256


def write(path, value):
    path = Path(path)
    temp = path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(value, indent=2, allow_nan=False)+'\n')
    temp.replace(path)


def segment(subject, run):
    if subject['segmentation']['mode'] == 'provided':
        path = run/'provided_labels.nii.gz'
        shutil.copyfile(subject['segmentation']['labels'],path)
        return path
    from capstone_mri.segmentation import unet_studio as unet
    cfg = unet.load_config(subject['segmentation']['config'])
    cfg['t1'] = subject['t1']
    cfg['output_root'] = str(run/'segmentation')
    check = unet.plan(cfg)
    if not check['ready']:
        raise ValueError('UNet preflight failed: '+ '; '.join(check['errors']))
    result = unet.execute(cfg,check)
    return result/'segmentation_labels.nii.gz'


def segmentation_boundaries(labels, run):
    from capstone_mri.segmentation.boundaries import execute
    return execute(labels, run/'segmentation_boundaries')


def refine(subject, labels, run):
    from capstone_mri.segmentation.edge_refine import execute
    dest = run/'edge_refinement'
    execute(Namespace(t1=subject['t1'], labels=str(labels), edges=None, output=str(dest),
        t1_sha256=sha256(subject['t1']),labels_sha256=sha256(labels),edges_sha256=None,
        band_mm=subject['edge_refinement']['band_mm'],iterations=subject['edge_refinement']['iterations']))
    report = json.loads((dest/'COMPLETED.json').read_text())
    if not report['converged']:
        raise ValueError('Edge refinement did not converge within the configured iteration budget')
    return dest/'segmentation_refined_experimental.nii.gz'


def align(subject, labels, run):
    from .alignment import align as implementation
    return implementation(subject,labels,run/'alignment')


def preflight(subject):
    """Allocated-node validation before any external scientific command."""
    import nibabel as nib
    import numpy as np
    from .alignment import validate_scalar,same_grid
    if subject['rumba']['ordering_evidence'].strip().upper().startswith('REPLACE'):
        raise ValueError('Replace the template sphere ordering evidence before execution')
    for path in input_paths(subject).values():
        if not Path(path).is_file(): raise ValueError('Missing input: '+path)
    for exe in ['3dedge3','antsRegistrationSyNQuick.sh','antsApplyTransforms','CreateJacobianDeterminantImage']:
        if not shutil.which(exe): raise ValueError('Required executable not on PATH: '+exe)
    ref = nib.load(subject['rumba']['reference'])
    target = nib.load(subject['registration']['target_t1'])
    t1 = nib.load(subject['t1'])
    for im in [ref,target,t1]: validate_scalar(im)
    if not same_grid(ref,target): raise ValueError('Registration target must be in the final diffusion reference grid')
    from capstone_mri.tractography.corrected import load_sphere
    load_sphere(dict(sphere_vertices=subject['rumba']['vertices'],sphere_type=subject['rumba']['sphere_type'],
        sphere_coordinate_frame='voxel',sphere_ordering_evidence=subject['rumba']['ordering_evidence']))
    fodf = nib.load(subject['rumba']['fodf'])
    vertices = np.loadtxt(subject['rumba']['vertices'])
    if vertices.ndim != 2 or vertices.shape[1] != 3 or len(vertices) < 4 or not np.isfinite(vertices).all() or not np.allclose(np.linalg.norm(vertices,axis=1),1,atol=1e-3,rtol=0):
        raise ValueError('vertices must be an N x 3 text file of finite unit vectors')
    if len(np.unique(np.round(vertices,6),axis=0)) != len(vertices): raise ValueError('Duplicate sphere vertices')
    if fodf.shape != ref.shape+(len(vertices),) or not np.allclose(fodf.affine,ref.affine,atol=1e-5,rtol=0):
        raise ValueError('fODF sampled amplitudes must match reference grid and vertex count; SH coefficients are unsupported')
    if subject['segmentation']['mode'] == 'provided':
        lab = nib.load(subject['segmentation']['labels'])
        if not same_grid(lab,t1): raise ValueError('Provided labels must already match native T1')
    # T2 is recorded as companion input; it is not silently resampled or fed to the T1 model.
    if subject.get('t2'): validate_scalar(nib.load(subject['t2']))
    return {key:{'path':path,'sha256':sha256(path)} for key,path in input_paths(subject).items()}


def prepare(cfg, subject):
    require_compute_job()
    root = Path(cfg['output_root']).resolve()
    if not root.is_relative_to(outputs_dir().resolve()):
        raise ValueError('Pipeline output_root must be under the ignored project outputs directory')
    inputs = preflight(subject)
    run = root/subject['id']/datetime.now(timezone.utc).strftime('run_%Y%m%dT%H%M%S%fZ')
    run.mkdir(parents=True,exist_ok=False)
    write(run/'resolved_config.json',cfg)
    code_root = Path(__file__).resolve().parents[1]
    for source in code_root.rglob('*.py'):
        destination = run/'code'/source.relative_to(code_root)
        destination.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,destination)
    record = dict(status='running',subject=subject['id'],config_fingerprint=fingerprint(cfg),
        job_id=os.environ.get('SLURM_JOB_ID'),inputs=inputs,stages={}, experimental=True,
        versions={k:importlib.metadata.version(k) for k in ['numpy','nibabel','scipy','dipy']},
        python=sys.version, source_sha256=source_hashes(),
        loaded_modules=os.environ.get('LOADEDMODULES','').split(':'),
        tool_paths={name:shutil.which(name) for name in ['3dedge3','antsRegistrationSyNQuick.sh','antsApplyTransforms','CreateJacobianDeterminantImage']},
        scientific_scope='Existing sampled RUMBA fODF, historical rhesus T1 model or provided 0–5 labels; no fODF fitting or T2 inference')
    write(run/'run.json',record)
    try:
        labels = segment(subject,run)
        record['stages']['segmentation'] = artifact(labels)
        write(run/'run.json',record)
        boundaries = segmentation_boundaries(labels,run)
        record['stages']['segmentation_boundaries'] = artifact(boundaries)
        record['stages']['segmentation_boundary_report'] = artifact(boundaries.parent/'COMPLETED.json')
        write(run/'run.json',record)
        refined = refine(subject,labels,run)
        record['stages']['edge_refinement'] = artifact(refined)
        write(run/'run.json',record)
        aligned,audit = align(subject,refined,run)
        record['stages']['alignment'] = artifact(aligned)
        record['stages']['alignment_audit'] = artifact(audit)
        record['status'] = 'awaiting_review'
        write(run/'run.json',record)
        write(run/'review.template.json',dict(accepted=False,evidence='',
            subject=subject['id'],config_fingerprint=fingerprint(cfg),
            refined_labels_sha256=sha256(refined),aligned_labels_sha256=sha256(aligned),
            alignment_audit_sha256=sha256(audit)))
    except BaseException as error:
        record.update(status='failed',error=str(error))
        write(run/'run.json',record)
        raise
    return run


def source_hashes():
    root = Path(__file__).resolve().parents[1]
    return {str(p.relative_to(root)):sha256(p) for p in root.rglob('*.py')}


def artifact(path):
    return {'path':str(Path(path).resolve()),'sha256':sha256(path)}


def verify(run, cfg):
    run = Path(run).resolve()
    record = json.loads((run/'run.json').read_text())
    if record['config_fingerprint'] != fingerprint(cfg): raise ValueError('Configuration differs from prepared run')
    if record['status'] != 'awaiting_review': raise ValueError('Only an awaiting_review run can enter tracking')
    if record['source_sha256'] != source_hashes(): raise ValueError('Pipeline code changed since preparation; start a new run')
    for item in [*record['inputs'].values(),*record['stages'].values()]:
        if sha256(item['path']) != item['sha256']: raise ValueError('Input/stage output changed since preparation: '+item['path'])
    boundary_report = json.loads((run/'segmentation_boundaries/COMPLETED.json').read_text())
    if boundary_report.get('status') != 'complete': raise ValueError('Segmentation boundaries have not completed')
    if boundary_report['source_sha256'] != record['stages']['segmentation']['sha256']:
        raise ValueError('Segmentation boundary report references a different segmentation')
    for name,digest in boundary_report['output_sha256'].items():
        if sha256(run/'segmentation_boundaries'/name) != digest:
            raise ValueError('Segmentation boundary artifact changed: '+name)
    refined_report = json.loads((run/'edge_refinement/COMPLETED.json').read_text())
    for name,digest in refined_report['output_sha256'].items():
        if sha256(run/'edge_refinement'/name) != digest: raise ValueError('Edge refinement artifact changed: '+name)
    if not refined_report['converged']: raise ValueError('Refinement has not converged')
    audit = json.loads(Path(record['stages']['alignment_audit']['path']).read_text())
    if audit.get('passed') is not True: raise ValueError('Registration QC has not passed')
    for path,digest in audit['sources'].items():
        if sha256(path) != digest: raise ValueError('Alignment source/transform changed: '+path)
    return record


def review_record(cfg, record, review_path):
    expected = dict(subject=record['subject'],config_fingerprint=fingerprint(cfg),
        refined_labels_sha256=record['stages']['edge_refinement']['sha256'],
        aligned_labels_sha256=record['stages']['alignment']['sha256'],
        alignment_audit_sha256=record['stages']['alignment_audit']['sha256'])
    if review_path:
        review = json.loads(Path(review_path).read_text())
        if review.get('accepted') is not True or not str(review.get('evidence','')).strip():
            raise ValueError('Manual review needs accepted:true and nonempty evidence')
        for key,value in expected.items():
            if review.get(key) != value: raise ValueError('Review does not match this run: '+key)
        return {**review,'policy':'manual'}
    if cfg['review_policy'] != 'automatic_experimental':
        raise ValueError('Manual policy: inspect QC and provide --review with this run’s completed review template')
    return dict(**expected,accepted=True,policy='automatic_experimental',
        evidence='Explicit automatic_experimental configuration; refinement converged and registration geometric/intensity QC passed. No human anatomical review or validated improvement is claimed.')


def track(cfg, run, review_path=None):
    require_compute_job()
    run = Path(run).resolve()
    if not run.is_relative_to(Path(cfg['output_root']).resolve()) or not run.is_relative_to(outputs_dir().resolve()):
        raise ValueError('Prepared run must be inside the configured ignored outputs directory')
    lock = run/'tracking.lock'
    try:
        handle = lock.open('x')
    except FileExistsError:
        raise ValueError('This prepared run already has a tracking process/lock') from None
    try:
        handle.close()
        return _track_locked(cfg,run,review_path)
    finally:
        lock.unlink()


def _track_locked(cfg, run, review_path):
    from capstone_mri.tractography import corrected
    run = Path(run).resolve()
    record = verify(run,cfg)
    subject = next(s for s in cfg['subjects'] if s['id']==record['subject'])
    review = review_record(cfg,record,review_path)
    write(run/'review.json',review)
    c = dict(source_labels=record['stages']['edge_refinement']['path'],
        source_labels_sha256=record['stages']['edge_refinement']['sha256'],
        aligned_labels=record['stages']['alignment']['path'],
        aligned_labels_sha256=record['stages']['alignment']['sha256'],
        alignment_audit=record['stages']['alignment_audit']['path'],
        alignment_audit_sha256=record['stages']['alignment_audit']['sha256'],
        alignment_review=review,wm_labels=[1],gm_labels=[2,3,4],excluded_labels=[0,5],
        reference=subject['rumba']['reference'],fodf=subject['rumba']['fodf'],
        sphere_vertices=subject['rumba']['vertices'],sphere_type=subject['rumba']['sphere_type'],sphere_coordinate_frame='voxel',
        sphere_ordering_evidence=subject['rumba']['ordering_evidence'],output_root=str(run/'tractography'))
    for key in ['left_atlas','right_atlas']:
        if subject['tracking'].get(key): c[key]=subject['tracking'][key]
    config_path = run/'tracking_config.json'
    write(config_path,c)
    c = corrected.load_config(config_path)
    record['status']='tracking'
    write(run/'run.json',record)
    try:
        result = corrected.execute(c,subject['tracking']['seed_stride'],subject['tracking']['max_seeds'])
        if not (result/'COMPLETED.json').is_file(): raise RuntimeError('Tracking has no completion marker')
        record['stages']['tractogram'] = artifact(result/'tractography.trk')
        record['stages']['density'] = artifact(result/'density_map.nii.gz')
        record.update(status='complete',tracking_directory=str(result),review=review,
            tracking_summary=json.loads((result/'summary.json').read_text()))
        write(run/'run.json',record)
        # Packaging failure must not produce a pipeline completion marker.
        package(run)
        write(run/'COMPLETED.json',record)
    except BaseException as error:
        record.update(status='failed',error=str(error))
        write(run/'run.json',record)
        raise
    return run


def package(run):
    """Portable review bundle; leave large source MRI/fODF and warps in run storage."""
    selected = []
    for p in run.rglob('*'):
        if not p.is_file(): continue
        if p.suffix in ['.json','.txt','.png','.csv','.py'] or p.name in [
            'segmentation_edges.nii.gz','segmentation_edges_mask.nii.gz','afni.log',
            'tractography.trk','density_map.nii.gz','segmentation_refined_experimental.nii.gz',
            'segmentation_with_edges_RGB.nii.gz','edges_display_mask.nii.gz','changed_voxels.nii.gz',
            'refined_labels_dwi.nii.gz','wm_mask.nii.gz','gm_mask.nii.gz','excluded_not_csf_mask.nii.gz']:
            selected.append(p)
    write(run/'package_manifest.json',{'files':{str(p.relative_to(run)):sha256(p) for p in selected},
        'note':'Source MRI, fODF, nonlinear transforms and full continuous T1-intensity edges remain at paths in run.json and alignment_audit.json. RGB overlays are display only. Tissue maps are not measured partial volumes or pure CSF.'})
    archive = run/'deliverables.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for p in [*selected,run/'package_manifest.json']:
            z.write(p,str(p.relative_to(run)))
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None: raise RuntimeError('ZIP integrity check failed')
    write(run/'package.json',artifact(archive))
