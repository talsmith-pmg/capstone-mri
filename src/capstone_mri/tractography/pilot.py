"""Run only through Slurm. Reuses supplied Mono fODF; no preprocessing."""
import os
from capstone_mri.runtime import require_compute_job
require_compute_job()
from pathlib import Path
from datetime import datetime, timezone
import json, importlib.metadata as md
import numpy as np
import nibabel as nib
from dipy.data import get_sphere
from dipy.core.sphere import HemiSphere
from dipy.direction import ProbabilisticDirectionGetter
from dipy.tracking.local_tracking import ParticleFilteringTracking
from dipy.tracking.stopping_criterion import CmcStoppingCriterion
from dipy.tracking.streamline import Streamlines
from dipy.io.stateful_tractogram import StatefulTractogram, Space
from dipy.io.streamline import save_trk
from capstone_mri.paths import mono_data, outputs_dir
data=mono_data()
out=Path(os.environ.get('MONO_OUTPUT', outputs_dir() / 'tractography'))/('pilot_'+os.environ['SLURM_JOB_ID']+'_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f'))
out.mkdir(parents=True,exist_ok=False)
ref=nib.load(data/'Mono20221220_gslider_78dir_dwi.nii.gz') # header only
maps=[]
for tissue in ['wm','gm','csf']:
    im=nib.load(data/f'T1_acpc_{tissue}_mask_warped.nii.gz')
    assert im.shape==ref.shape[:3] and np.allclose(im.affine,ref.affine)
    a=im.get_fdata()
    assert np.isfinite(a).all() and a.min()>=0 and a.max()<=1
    maps.append(a)
wm,gm,csf=maps
# Sample up to 125 WM voxels across the mask; use original 8 seeds/voxel.
voxels=np.argwhere(wm>0)
assert len(voxels)>0
rng=np.random.default_rng(42)
voxels=voxels[rng.choice(len(voxels),size=min(125,len(voxels)),replace=False)]
offsets=np.array([[x,y,z] for x in [-.25,.25] for y in [-.25,.25] for z in [-.25,.25]])
seeds=nib.affines.apply_affine(ref.affine,(voxels[:,None,:]+offsets).reshape(-1,3))
sphere=HemiSphere.from_sphere(get_sphere(name='repulsion724'))
f=nib.load(data/'rumba_fodf_Mono_Dec_78dir_600iter.nii.gz')
assert f.shape==ref.shape[:3]+(len(sphere.vertices),) and np.allclose(f.affine,ref.affine)
params=dict(max_cross=3,maxlen=200,pft_back_tracking_dist=1,pft_front_tracking_dist=.5,particle_count=15,return_all=False,random_seed=42)
(out/'parameters.json').write_text(json.dumps({'packages':{p:md.version(p) for p in ['numpy','dipy','nibabel']},'input_fodf':str(f.get_filename()),'seed_count':len(seeds),'sampled_WM_voxels':len(voxels),'sphere':'HemiSphere(repulsion724); original ordering assumed','step_size_mm':.2,'max_angle_degrees':30,'tracking':params},indent=2))
nib.save(nib.Nifti1Image(np.isin(np.arange(np.prod(wm.shape)).reshape(wm.shape),np.ravel_multi_index(voxels.T,wm.shape)).astype(np.uint8),ref.affine),out/'sampled_seed_voxels.nii.gz')
print('Output:',out,'Seeds:',len(seeds),flush=True)
print('Loading supplied fODF; not fitting a model.',flush=True)
odf=f.get_fdata()
# Check one slice at a time to avoid another full-sized boolean array.
for z in range(odf.shape[2]):
    assert np.isfinite(odf[:,:,z,:]).all() and odf[:,:,z,:].min()>=0
criterion=CmcStoppingCriterion.from_pve(wm,gm,csf,step_size=.2,average_voxel_size=float(np.mean(ref.header.get_zooms()[:3])))
dg=ProbabilisticDirectionGetter.from_pmf(odf,max_angle=30,sphere=sphere)
tracks=Streamlines(ParticleFilteringTracking(dg,criterion,seeds,ref.affine,step_size=.2,**params))
save_trk(StatefulTractogram(tracks,ref,Space.RASMM),str(out/'pilot.trk'))
assert (out/'pilot.trk').is_file(), 'Tractogram file was not created'
lengths=np.array([np.linalg.norm(np.diff(t,axis=0),axis=1).sum() for t in tracks])
summary={'streamlines':len(tracks),'seed_count':len(seeds),'length_mm_min_median_max':np.percentile(lengths,[0,50,100]).tolist() if len(lengths) else None}
(out/'summary.json').write_text(json.dumps(summary,indent=2))
print(summary,flush=True)
