from pathlib import Path
import nbformat as nb
p=Path(__file__).resolve().parents[1] / 'notebooks'
n=nb.v4.new_notebook()
def md(s): n.cells.append(nb.v4.new_markdown_cell(s))
def code(s): n.cells.append(nb.v4.new_code_cell(s))
md('''# Mono: inspect first, track on Alliance later
Mono is already preprocessed, per Dr. Amir Shmuel. No preprocessing or registration is run here. Original files remain read-only inputs. This cleaned companion retains the original tracking parameters but does not claim exact numerical reproduction: original DIPY version, random seed and result provenance are unknown.

Run the inspection cells locally. Heavy cells require an allocated Alliance compute job and explicit opt-in. Cluster launch templates are in cluster/. Review account, environment and resources before submitting.''')
code('''from pathlib import Path
import os, sys, json, subprocess
import numpy as np
import nibabel as nib
from capstone_mri.paths import project_root, mono_data, outputs_dir
ROOT = project_root()
DATA = mono_data()
assert DATA.is_dir(), f'Set MONO_DATA to your dataset directory: {DATA}'
DWI = DATA / 'Mono20221220_gslider_78dir_dwi.nii.gz'
FODF = DATA / 'rumba_fodf_Mono_Dec_78dir_600iter.nii.gz'
TRK = DATA / 'Mono_Dec20_rumba_stps02mm_cmc_78dir_more_iter.trk'
ref = nib.load(DWI) # header/proxy only
print('DWI:', ref.shape, ref.header.get_zooms(), nib.aff2axcodes(ref.affine))
f = nib.load(FODF)
print('fODF float64 memory GB:', np.prod(f.shape)*8/1e9)
t = nib.streamlines.load(TRK, lazy_load=True)
print('Existing streamline count:', t.header['nb_streamlines'])''')
md('''## Local orientation
Run `capstone-mri inspect results --execute` in a dedicated analysis environment, then view `outputs/learning/orientation.png`. It samples only the first 1,000 tracks, which may be spatially biased. The cyan points are track points within 1 voxel of the displayed slice, not a complete tract rendering. Inspect the full tractogram later in a local viewer after checking anatomy.

b0 is a low-diffusion-weighting anatomical reference. The aligned T1 adds tissue detail. WM/GM/CSF maps guide seeding and stopping; labels assign endpoints to named regions. fODF stores possible fibre directions at each voxel, not streamlines. TRK stores reconstructed paths, not directly measured axons.''')
md('''## Heavy computation gate
Use a cluster Python environment with numpy, nibabel, DIPY, pandas and matplotlib (plus Jupyter for interactive use). Do not install into FSL's managed environment. Record package versions with every run. A starting memory request of 48–64 GiB is an estimate to validate with a small pilot and measured peak RSS, not a guarantee. The fODF alone is 10.44 GiB; direction getters, seeds and retained tracks add memory. CPU tracking does not require a GPU.

`MONO_RUN_HEAVY=1` must be set inside an allocated Slurm job. Output goes to a new directory. The default pilot subsamples seeds; set `MONO_SEED_STRIDE=1` only after a successful pilot to use the original density.''')
code('''from capstone_mri.runtime import require_compute_job
require_compute_job()
assert os.environ.get('MONO_RUN_HEAVY') == '1', 'Stop: MONO_RUN_HEAVY=1 required inside a compute job.'
from datetime import datetime, timezone
import importlib.metadata as metadata
from dipy.data import get_sphere
from dipy.core.sphere import HemiSphere
from dipy.direction import ProbabilisticDirectionGetter
from dipy.tracking import utils
from dipy.tracking.local_tracking import ParticleFilteringTracking
from dipy.tracking.stopping_criterion import CmcStoppingCriterion
from dipy.tracking.streamline import Streamlines
from dipy.io.stateful_tractogram import StatefulTractogram, Space
from dipy.io.streamline import save_trk
RUN = Path(os.environ.get('MONO_OUTPUT', outputs_dir() / 'tractography')) / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
RUN.mkdir(parents=True, exist_ok=False)
assert DATA.resolve() not in RUN.resolve().parents, 'Outputs must be outside original dataset'
versions = {x:metadata.version(x) for x in ['numpy','nibabel','dipy']}
print(versions, RUN)''')
code('''maps = []
for name in ['wm','gm','csf']:
    image = nib.load(DATA / f'T1_acpc_{name}_mask_warped.nii.gz')
    assert image.shape == ref.shape[:3] and np.allclose(image.affine, ref.affine)
    a = image.get_fdata()
    assert np.isfinite(a).all() and a.min() >= 0 and a.max() <= 1, 'Check tissue map values'
    maps.append(a)
wm, gm, csf = maps
print('Tissue-sum range:', (wm+gm+csf).min(), (wm+gm+csf).max())
# Preserve original seeding rule: every nonzero WM voxel, 2 seeds per axis (8/voxel).
seeds = utils.seeds_from_mask(wm > 0, ref.affine, density=2)
stride = int(os.environ.get('MONO_SEED_STRIDE', '100'))
assert stride >= 1
seeds = seeds[::stride]
sphere = HemiSphere.from_sphere(get_sphere(name='repulsion724'))
assert f.shape[:3] == ref.shape[:3] and np.allclose(f.affine, ref.affine)
assert f.shape[-1] == len(sphere.vertices), 'Sphere size mismatch'
# Same vertex ordering is assumed by original notebook; verify provenance before scientific use.
odf = f.get_fdata()
assert np.isfinite(odf).all() and odf.min() >= 0
step = 0.2
criterion = CmcStoppingCriterion.from_pve(wm, gm, csf, step_size=step, average_voxel_size=float(np.mean(ref.header.get_zooms()[:3])))
dg = ProbabilisticDirectionGetter.from_pmf(odf, max_angle=30, sphere=sphere)
params = dict(max_cross=3, step_size=step, maxlen=200, pft_back_tracking_dist=1, pft_front_tracking_dist=0.5, particle_count=15, return_all=False, random_seed=42)
(RUN/'parameters.json').write_text(json.dumps({'versions':versions,'input':str(FODF),'seed_density':2,'seed_stride':stride,'seed_count':len(seeds),'tracking':params},indent=2))
tracks = Streamlines(ParticleFilteringTracking(dg, criterion, seeds, ref.affine, **params))
save_trk(StatefulTractogram(tracks, ref, Space.RASMM), str(RUN/'tractography.trk'))
print('Saved',len(tracks),'streamlines')''')
md('''## Connectivity: endpoints to atlas regions
Counts are symmetric streamline endpoint counts, not directional connection strengths. Label zero is background. Confirm that IDs 1–29 match the region names and hemisphere ordering before interpreting results. The external tracer CSV `flne_matrix_annotated_29_29.csv` is absent, so tracer comparisons are omitted. Their anatomical ordering, direction and normalization need verification.

A new random seed improves repeatability of this copy but cannot recover the unknown original random state. The original 0.2 mm step is physical distance; 30 degrees limits local turns; max_cross=3 limits seed starting directions; maxlen=200 limits tracking steps, not a 200 mm tract; PFT back/front distances are 1/0.5 mm; 15 particles are candidate paths used to recover difficult trajectories. These are notebook settings, not independently confirmed supervisor instructions.''')
code('''import pandas as pd
names = ['2','5','10','24c','46d','7A','7B','7m','8B','8l','8m','9/46d','9/46v','DP','F1','F2','F5','F7','MT','PBr','ProM','STPc','STPi','STPr','TEO','TEpd','V1','V2','V4']
for side in ['left','right']:
    im = nib.load(DATA / f'M132_{side}_label_in_Mono_Dec_HCP.nii.gz')
    assert im.shape == ref.shape[:3] and np.allclose(im.affine, ref.affine)
    raw = im.get_fdata()
    assert np.isfinite(raw).all() and np.allclose(raw, np.rint(raw)) and raw.min() >= 0, 'Noninteger atlas: investigate interpolation; do not silently truncate'
    labels = np.rint(raw).astype(np.int32)
    assert set(range(1,30)).issubset(set(np.unique(labels))), 'Missing expected atlas IDs'
    matrix = utils.connectivity_matrix(tracks, ref.affine, labels, symmetric=True, return_mapping=False)
    np.save(RUN/f'{side}_all_labels.npy', matrix)
    selected = matrix[1:30,1:30].copy()
    np.fill_diagonal(selected,0)
    pd.DataFrame(selected,index=names,columns=names).to_csv(RUN/f'{side}_29_regions.csv')
density = utils.density_map(tracks, ref.affine, ref.shape[:3])
nib.save(nib.Nifti1Image(density.astype(np.int32),ref.affine), RUN/'density_map.nii.gz')''')
md('''## Suggested experiments — after baseline QC
These are my suggestions, not instructions from Dr. Shmuel. First repeat the same parameters with several random seeds to estimate stochastic variation. Then change one parameter at a time, for example max_angle 20/30/40 degrees or seed density 1 versus 2. Keep inputs, output naming, versions and other settings fixed. Compare endpoint placement, accepted streamline counts, length distributions and normalized matrices; higher counts alone do not indicate greater accuracy. Never substitute the 181- or 724-direction fODFs for the 362-direction sphere without verifying their sphere ordering.

The original matrix correlation includes diagonal zeros and duplicated symmetric entries, and its Cohen-d function returns a column-wise array rather than a defensible single effect size. Those statistics are intentionally omitted pending a defined comparison question.''')
n.metadata={'kernelspec':{'display_name':'Python 3','language':'python','name':'python3'}}
nb.write(n,p/'Mono_tractography_clean.ipynb')
