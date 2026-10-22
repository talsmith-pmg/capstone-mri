> Reorganized on 22 October 2026. Historical findings retain their original investigation dates. Current setup and execution status: [SETUP.md](SETUP.md).

# Start here: explore Mono’s MRI

Dr. Shmuel confirmed that Mono is already preprocessed. These exercises use the supplied images and existing results. Do them one at a time.

## 1. Move one point through three views

**Open:** double-click `scripts/view-data.command` in the Capstone folder. It opens the b0 image in FSLeyes. If FSLeyes is already open with b0, use that window.

**Do:**

1. Hide all overlays except `b0_Mono20221220_gslider_78dir_dwi`.
2. Click inside the brain in one panel.
3. Find the crosshair in the other two panels. All three mark the same point.
4. Scroll a few slices in the axial panel—the cut separating upper and lower parts of the head.

**Look for:** the axial image changes. The crosshair moves up/down in the coronal and sagittal panels. You are moving one point through a 3D volume.

Repeat by scrolling the coronal panel (front/back), then the sagittal panel (left/right).

**Labels:** L/R = left/right; A/P = anterior/posterior (front/back); S/I = superior/inferior (up/down). Follow those labels rather than assuming screen-left is anatomical left.

**Stop when:** you can predict which direction the crosshair will move in the other panels before you scroll.

## 2. Compare b0 with the aligned T1

**Open:** use Add overlay (+) in FSLeyes and select:

[Aligned T1: outputWarped.nii.gz](../inputs/Mono20221220_Dec_78dir/T1_to_DWI_transform/outputWarped.nii.gz)

**Do:**

1. Keep b0 visible underneath the T1.
2. Click a recognisable brain boundary.
3. Toggle the eye icon beside `outputWarped` off and on.
4. Repeat at another slice and in another plane.

**Look for:** brightness and tissue contrast change, but the same anatomical boundary should stay near the same crosshair position. “Warped” means this T1 has already been transformed to align with the diffusion image.

**Potential problem:** a boundary consistently jumps sideways when you toggle. Record where it happens; we can investigate the alignment.

## 3. Compare the tissue masks

**Open:** add these files from the Mono folder:

- [White-matter mask](../inputs/Mono20221220_Dec_78dir/T1_acpc_wm_mask_warped.nii.gz)
- [Grey-matter mask](../inputs/Mono20221220_Dec_78dir/T1_acpc_gm_mask_warped.nii.gz)
- [CSF mask](../inputs/Mono20221220_Dec_78dir/T1_acpc_csf_mask_warped.nii.gz)

**Do:**

1. Keep the T1 or b0 as the anatomical background.
2. Show only one tissue mask at a time.
3. Select that mask in the overlay list and reduce its opacity to about 40%.
4. If zero-valued background obscures the anatomy, raise the mask’s minimum display value above zero, for example to 0.5. The supplied masks contain only 0 and 1.
5. At the same crosshair position, switch between WM, GM and CSF.
6. Repeat in the cerebrum, cerebellum and brainstem.

**Look for:** which parts of the anatomy each mask includes. WM identifies axon-rich tissue; GM identifies tissue rich in neuron cell bodies and synapses; CSF identifies fluid spaces.

**Potential problem:** a mask shifted away from the anatomy, or tissue classifications that look implausible across several slices. Thin cerebellar grey matter may be hard to resolve at 1 mm resolution. These masks are supplied classifications, not anatomical ground truth.

## 4. Understand the existing track preview

**Open:** [orientation.png](../outputs/learning/orientation.png).

**Look at:**

- Left: one b0 slice.
- Middle: the same slice with the WM mask.
- Right: points from existing streamlines that lie near that slice.

The right panel uses the first 1,000 tracks, not a random whole-brain sample. Only points near this slice appear, so it is poor for seeing complete paths. Its sparse, one-sided appearance does not establish missing connections.

**Next viewing exercise:** prepare a small 3D tract subset with thicker lines so you can follow complete paths. That exercise is not prepared yet; this preview is not a substitute for it.

## 5. Run the small inspection script

This exercise teaches what the script creates. It does not generate new tractography.

**Go to:** Terminal. Paste:

```sh
cd "/Users/talsmith/Desktop/School Documents/Capstone"
# Use the dedicated environment described in SETUP.md.
python scripts/capstone inspect results --execute
```

**Expected message:** `Wrote orientation.png and inspection.json; source files untouched.`

**Open:** [inspection.json](../outputs/learning/inspection.json). Search for these filenames and read their `shape` entries:

| Search for | Expected shape | What to notice |
|---|---|---|
| `b0_Mono20221220_gslider_78dir_dwi.nii.gz` | `[220, 220, 80]` | Three spatial dimensions: one 3D image. |
| `Mono20221220_gslider_78dir_dwi.nii.gz` | `[220, 220, 80, 78]` | Same spatial grid, plus 78 measurement volumes. |
| `rumba_fodf_Mono_Dec_78dir_600iter.nii.gz` | `[220, 220, 80, 362]` | Same grid, plus 362 estimated direction values per voxel. These are not 362 acquired images. |

Search for `header_streamlines`. The two supplied TRKs report **289,463** and **335,281** paths. These are estimated paths, not counts of actual nerve fibres.

**Open the code:** [inspection.py](../src/capstone_mri/inspection.py). Search for:

- `nib.load`: opens image metadata and a data proxy; it does not immediately load the whole image array.
- `z=40`: selects the slice shown in the preview.
- `if i>=1000: break`: limits the number of tracks inspected.
- `fig.savefig`: writes the preview image.

**Optional code experiment:** change `z=40` to `z=35`, rerun the command, and reopen the preview. The anatomy changes because you selected another slice. Change it back afterward. This replaces only the generated preview/report in `outputs/learning/`.

## 6. Find the tracking code—read it for now

**Open:** [Mono_tractography_clean.ipynb](../notebooks/Mono_tractography_clean.ipynb).

Search for `ParticleFilteringTracking`. The call creates estimated paths by following the supplied fibre-direction information through the tissue maps.

Find these settings near the call:

| Setting | Meaning | Later observation |
|---|---|---|
| `step_size=0.2` | Advance 0.2 mm at each tracking step. | How finely a path is sampled. |
| `max_angle=30` | Limit local direction changes to 30 degrees. | How sharply paths can bend. |
| `density=2` | Place two seeds per voxel axis: eight starting points per included WM voxel. | How many starting points are tried. |
| `random_seed=42` | Fix the random-number starting state. | Whether repeated runs give stable results in the same environment. |

**Do not use Run All on your Mac.** The selected direction array alone needs about 11.2 GB RAM; your Mac has 8 GB. The notebook blocks heavy cells until they run inside an explicitly enabled Alliance compute job.

Before we configure that job, identify your Alliance cluster hostname and Slurm allocation/account. The CCDB website is the account portal; it does not identify those details.

## Later: controlled experiments

These are my suggestions, not instructions from Dr. Shmuel. After a baseline run works on the cluster, first repeat it with another random seed. Then change one parameter at a time and compare the resulting paths and measurements. We will write exact commands and observations for each experiment when that stage is ready.

[Technical findings and missing dependencies](TECHNICAL_REFERENCE.md) are kept separately so this file stays focused on exercises.
