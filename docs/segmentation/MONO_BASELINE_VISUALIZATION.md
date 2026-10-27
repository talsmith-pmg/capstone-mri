# Mono MRI — Baseline Visualization and Tissue Masks

**Date:** October 26, 2026  
**Status:** Visualization completed; new segmentation pending  
**Dataset:** `Mono20221220_Dec_78dir`

## Objective

Inspect Mono's structural T1 MRI and existing GM/WM/CSF masks to understand the expected segmentation outputs before developing a reproducible segmentation workflow for new macaque subjects.

## Environment

- macOS
- Python 3.10.13
- FSL installed locally; FSLeyes 1.20.1
- Alliance Narval SSH access verified
- All commands below run locally from the repository root

## Required Files

Place these files in `inputs/Mono20221220_Dec_78dir/`:

- `Mono20221220_gslider_78dir_t1.nii.gz`
- `Mono20221220_gslider_78dir_t1_mask.nii.gz`
- `b0_Mono20221220_gslider_78dir_dwi.nii.gz`
- `T1_acpc_wm_mask_warped.nii.gz`
- `T1_acpc_gm_mask_warped.nii.gz`
- `T1_acpc_csf_mask_warped.nii.gz`

## Step 1 — Structural T1 Visualization

```bash
fsleyes \
  inputs/Mono20221220_Dec_78dir/Mono20221220_gslider_78dir_t1.nii.gz \
  inputs/Mono20221220_Dec_78dir/Mono20221220_gslider_78dir_t1_mask.nii.gz
```

**Observations:**

- Successfully visualized Mono's T1 MRI in sagittal, coronal, and axial views.
- The T1 contains anatomical intensity information.
- The binary T1 brain mask identifies voxels included in the brain region; it does not distinguish GM, WM, and CSF.
- Toggling the brain mask allows inspection of the original T1 contrast.

## Step 2 — Tissue Mask Visualization

```bash
fsleyes \
  inputs/Mono20221220_Dec_78dir/b0_Mono20221220_gslider_78dir_dwi.nii.gz \
  inputs/Mono20221220_Dec_78dir/T1_acpc_wm_mask_warped.nii.gz \
    -ot mask -mc 0.2 0.5 1 -t 0.5 1.5 -a 40 \
  inputs/Mono20221220_Dec_78dir/T1_acpc_gm_mask_warped.nii.gz \
    -ot mask -mc 1 0.5 0.2 -t 0.5 1.5 -a 40 \
  inputs/Mono20221220_Dec_78dir/T1_acpc_csf_mask_warped.nii.gz \
    -ot mask -mc 0.2 1 0.6 -t 0.5 1.5 -a 40
```

**Visualization colors:**

- Blue: white matter (WM)
- Orange: gray matter (GM)
- Green: cerebrospinal fluid (CSF)

**Observations:**

- Successfully displayed all three supplied tissue masks over the b0 diffusion reference image.
- The masks identify distinct tissue regions and appear broadly anatomically plausible; quantitative validation has not been performed.
- The supplied masks are binary (0/1) and have been transformed into diffusion space.
- Their blocky appearance is expected due to the approximately 1 mm diffusion voxel resolution and high display zoom.
- The `-t 0.5 1.5` display threshold successfully shows mask values of 1.

## Key Distinctions

| Image | Purpose |
|---|---|
| Structural T1 | High-resolution anatomical reference |
| T1 brain mask | Identifies the brain region |
| b0 | Diffusion MRI reference without diffusion weighting |
| GM/WM/CSF masks | Identify individual tissue classes in diffusion space |

## Current Status and Next Steps

**Completed:** Local environment verified; Mono reference files acquired; structural and tissue-mask visualization reproduced.

**Not completed:** New tissue segmentation, quantitative mask comparison, registration of newly generated masks, or scientific validation.

**Next:**

1. Review the existing experimental UNet-Studio adapter and segmentation configuration.
2. Prepare an appropriate rhesus T1 model and Linux execution environment on Alliance.
3. Generate new tissue masks from Mono's original T1 MRI.
4. Evaluate the new masks and compare them with Mono's supplied reference masks in the appropriate coordinate space.
5. Investigate how to obtain a valid CSF mask; UNet-Studio's documented "other" class is not pure CSF.

**Important:** The supplied masks were only visualized, not regenerated. Their original segmentation method remains unconfirmed.
