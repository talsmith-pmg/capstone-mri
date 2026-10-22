# Inputs and outputs

All contents of `inputs/` and `outputs/` are ignored by Git, with no tracked exceptions. Model weights and installed tools are ignored too. `.gitignore` includes additional image/tract/array patterns to reduce accidental data commits outside these folders.

## Supplied baseline inputs

`inputs/Mono20221220_Dec_78dir/` contains the entire supplied Mono bundle. This includes the structural T1 and brain mask, corrected DWI/b0/gradients, tissue masks in diffusion space, registration artifacts, region atlases, supplied fODFs/peaks/fractions, full tractograms and supplied connectivity artifacts. Their presence under inputs means they are inputs to this project, not that they are raw scanner data.

The two full tractograms are:

- `Mono_Dec20_rumba_stps02mm_cmc_78dir.trk`: header reports 289,463 streamlines.
- `Mono_Dec20_rumba_stps02mm_cmc_78dir_more_iter.trk`: header reports 335,281 streamlines; selected by the original notebook.

Those counts come from the earlier inspection; they were not regenerated during reorganization.

Other inputs:

- `inputs/models/unet_studio/`: external model weights.
- `inputs/reference/`: project statement and complete original notebook, including its saved output data.
- `inputs/raw/`: reserved for future subject/session acquisitions; do not mix those with supplied preprocessed Mono data.

The tracked original notebook in `legacy/supplied/` retains all original source cells, but saved outputs/execution counts are stripped. The complete original notebook is retained under ignored reference inputs.

## Existing generated outputs

- `outputs/tractography/pilot_22544500/`: supplied prior pilot result and parameters.
- `outputs/learning/`: earlier inspection PNG/JSON, display tract subset, matrix display array and mind-map data.
- `outputs/provenance/`: original investigation audits, cell exports, source hashes, search hits and QC views.
- `outputs/provenance/unet_studio_reference/`: archived upstream source snapshots and model/package metadata.
- `outputs/segmentation/`: interrupted local run, preflight and execution records; no completed segmentation exists from that run.
- `outputs/dsi_studio/`: the locally created b0 GQI `.fz` file. This is preserved as an artifact, not endorsed as a valid diffusion reconstruction from a single b0.

Historical JSON/text logs retain the paths recorded at the time. They are evidence records and were not rewritten to pretend they were generated after migration. Use `docs/migration_manifest.json` to resolve old locations.

## Coordinate spaces

The native structural T1 is 0.5 mm isotropic. Supplied diffusion-space tissue masks and full tractograms use the 1 mm diffusion grid. New structural-space segmentations cannot be substituted for diffusion-space masks by copying an affine or changing a filename. Registration, transform direction/order, reference and interpolation require an explicit reviewed workflow.

A `tissue_union_mask` from the UNet adapter excludes its others class; it is not a full brain mask containing all CSF. The model's others output is not pure CSF. The existing GM mask combines the model's three GM components as a stated design choice and retains each component separately.

## Sharing

Clone/push transfers code and documentation only. Transfer MRI data, models and runtime installations separately through an authorized channel. The code repository is private on GitHub; ignored data, models and installed applications are not included.
