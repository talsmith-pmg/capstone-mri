"""Allocated-node native-T1 to diffusion-space structural T1 registration."""
import json
import os
from pathlib import Path
import subprocess
from .config import sha256
from capstone_mri.runtime import require_compute_job


def command(argv, log):
    with Path(log).open('a') as f:
        f.write(json.dumps(list(map(str, argv)))+'\n')
        f.flush()
        subprocess.run(list(map(str, argv)), stdout=f, stderr=subprocess.STDOUT, check=True)


def same_grid(a,b):
    import numpy as np
    return a.shape == b.shape and np.allclose(a.affine,b.affine,rtol=0,atol=1e-5)


def validate_scalar(image):
    import numpy as np
    if len(image.shape) != 3 or image.header.get_xyzt_units()[0] != 'mm':
        raise ValueError('Reference/anatomical images must be 3D with mm units')
    if not np.isfinite(image.affine).all() or abs(np.linalg.det(image.affine[:3,:3])) < 1e-8:
        raise ValueError('Invalid/singular spatial affine')
    if not (int(image.header['qform_code']) or int(image.header['sform_code'])):
        raise ValueError('Image has no coded spatial transform')


def align(subject, refined_labels, output):
    require_compute_job()
    import nibabel as nib
    import numpy as np
    from scipy.io import loadmat
    from capstone_mri.segmentation.unet_studio import make_qc
    output = Path(output)
    output.mkdir()
    target = subject['registration']['target_t1']
    reference = subject['rumba']['reference']
    t1 = subject['t1']
    fixed, ref, moving, lab = [nib.load(p) for p in [target,reference,t1,refined_labels]]
    for im in [fixed,ref,moving,lab]: validate_scalar(im)
    if not same_grid(fixed,ref) or not same_grid(moving,lab):
        raise ValueError('Diffusion-space target must match reference; refined labels must match native T1')
    prefix = output/'native_to_dwi_'
    log = output/'commands.log'
    env_seed = os.environ.get('ANTS_RANDOM_SEED')
    os.environ['ANTS_RANDOM_SEED'] = '42'
    try:
        command(['antsRegistrationSyNQuick.sh','-d','3','-f',target,'-m',t1,'-o',prefix,
                 '-t','s','-n',str(subject['registration']['threads']),'-p','f','-y','1','-e','42'],log)
    finally:
        if env_seed is None: os.environ.pop('ANTS_RANDOM_SEED',None)
        else: os.environ['ANTS_RANDOM_SEED'] = env_seed
    affine = output/'native_to_dwi_0GenericAffine.mat'
    warp = output/'native_to_dwi_1Warp.nii.gz'
    aligned = output/'refined_labels_dwi.nii.gz'
    command(['antsApplyTransforms','-d','3','-i',refined_labels,'-r',reference,'-o',aligned,
             '-n','NearestNeighbor','-t',warp,'-t',affine],log)
    jacobian = output/'deformation_jacobian.nii.gz'
    command(['CreateJacobianDeterminantImage','3',warp,jacobian,'0','1'],log)
    warped = nib.load(output/'native_to_dwi_Warped.nii.gz')
    label_image, jac_image = nib.load(aligned), nib.load(jacobian)
    if not all(same_grid(im,ref) for im in [warped,label_image,jac_image]):
        raise ValueError('Registered output geometry mismatch')
    labels = label_image.get_fdata(dtype=np.float32)
    if not np.isfinite(labels).all() or not np.isin(labels,range(6)).all():
        raise ValueError('Invalid nearest-neighbor labels')
    wm, gm = labels == 1, np.isin(labels,[2,3,4])
    if not wm.any() or not gm.any(): raise ValueError('Registration lost WM or GM')
    values = jac_image.get_fdata(dtype=np.float32)[wm|gm]
    mat = loadmat(affine)
    params = next(v for k,v in mat.items() if k.startswith('AffineTransform'))
    determinant = float(np.linalg.det(np.asarray(params).reshape(-1)[:9].reshape(3,3)))
    w = warped.get_fdata(dtype=np.float32)
    f = fixed.get_fdata(dtype=np.float32)
    if not np.isfinite(w).all() or not np.isfinite(f).all(): raise ValueError('Nonfinite structural image')
    valid = (w>0)&(f>0)
    if valid.sum() < 100 or w[valid].std() == 0 or f[valid].std() == 0:
        raise ValueError('Insufficient informative image overlap')
    correlation = float(np.corrcoef(w[valid],f[valid])[0,1])
    passed = bool(np.isfinite(values).all() and (values>0).all() and determinant>0 and correlation>=.8)
    report = dict(passed=passed, job_id=os.environ['SLURM_JOB_ID'],
        method='ANTs rigid + affine + SyN; native T1 to supplied diffusion-space structural T1',
        affine_determinant=determinant, nonpositive_jacobian_voxels=int((values<=0).sum()),
        jacobian_min_median_max=np.percentile(values,[0,50,100]).tolist() if np.isfinite(values).all() else None,
        registered_t1_correlation=correlation, minimum_correlation=.8,
        label_counts={str(k):int((labels==k).sum()) for k in range(6)},
        sources={str(p):sha256(p) for p in [t1,target,reference,refined_labels,affine,warp]},
        anatomical_validation='Not established by geometry or intensity-correlation checks')
    audit = output/'alignment_audit.json'
    audit.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    make_qc(warped,labels.astype(np.uint8),output)
    b0dir = output/'reference_qc'
    b0dir.mkdir()
    make_qc(ref,labels.astype(np.uint8),b0dir)
    if not passed: raise ValueError('Alignment geometric/intensity QC failed; see alignment_audit.json')
    return aligned,audit
