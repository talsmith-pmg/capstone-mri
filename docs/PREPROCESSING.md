# Preprocessing integration

Preprocessing is a separate stage before segmentation/registration/tracking. Mono was supplied preprocessed; reusing that baseline does not require repeating preprocessing.

The framework reserves `src/capstone_mri/preprocessing/`, `configs/preprocessing/template.json` and `capstone-mri preprocess plan`. `preprocess run` deliberately reports “not implemented.” The Slurm preprocessing template only prints the plan. No new preprocessing algorithm or inferred Mono recipe was implemented.

## Preserved examples

The supplied scripts are retained unchanged in `legacy/supplied/preprocessing_scripts/`:

- `code.sh`: conversion, TOPUP, EDDY and QC example.
- `sbatch_code.sh`: cluster example for that acquisition.
- `distortionCorrectionTopup.sh`: blip/fMRI distortion-correction helper with optional FLIRT steps.

They target a different 2026 acquisition and use hard-coded paths/settings. They do not create Mono's supplied GM/WM/CSF masks. Do not submit or run them unchanged.

Known issues from the earlier inspection include an all-ones EDDY mask despite its brain-mask name, manual acquisition-sign edits, a literal `bval` argument in one QC call, AP gradient paths in the PA QC call, and repeated QC output destinations. Acquisition metadata and units must be verified before adapting any of these examples. See [the provenance report](provenance/REPORT.md).

## Future executable pipeline boundary

1. Validate source images, gradient counts/order, phase-encoding vectors/signs and total readout time.
2. Convert acquisitions if necessary and document the conversion.
3. Build a reviewed brain mask and perform acquisition-appropriate motion/distortion correction; retain rotated gradient vectors and QC.
4. Prepare structural T1/T2 data and produce anatomically reviewed tissue classifications.
5. Register structural tissue maps into the final corrected diffusion reference space using an explicit transform chain and suitable interpolation.
6. Validate geometry, tissue classes and anatomical alignment before tracking.

The preprocessing template leaves unknown values empty rather than guessing them. Preserve conversion, acquisition parameters, software versions, commands and manual edits with every future run. Compute-heavy preprocessing belongs on Compute Canada / Alliance compute nodes.
