# Framework design

The package shares project paths and an execution boundary while keeping scientific operations in separate modules. The CLI is a thin planner/dispatcher. It lazily launches existing workflows, so viewing help never imports DIPY or starts image processing.

- `paths.py`: checkout, input/output and baseline subject resolution.
- `runtime.py`: common Compute Canada / Alliance warning and allocated-job check.
- `inspection.py`, `provenance/`: preserved local inspection and historical reporting logic.
- `tractography/pilot.py`: preserved sampled-seed PFT workflow.
- `tractography/notebook_run.py`: launches code cells from the existing cleaned notebook; tracking/connectivity calculations remain in that notebook.
- `segmentation/unet_studio.py`: existing experimental external-tool adapter, geometry/mask output and run records.
- `tractography/selection.py`, `bundles.py`, `io.py`: future operation boundaries; no filtering algorithms yet.
- `segmentation/tissue_maps.py`: future reviewed tissue-mapping boundary, particularly the unresolved CSF requirement.
- `preprocessing/pipeline.py`: placeholder for a reviewed acquisition-specific pipeline.

The experimental subject-independent pipeline is in `pipeline/`: standard-library
configuration/CLI planning, compute-guarded stage orchestration, explicit ANTs
alignment/QC, review records and packaging. It reuses `segmentation/edge_refine.py`
and `tractography/corrected.py`; the latter accepts an ordered sphere file for
new subjects instead of inheriting Mono's assumed sphere. See `PIPELINE.md`.

The original framework scope was setup and migration. Existing modules/notebooks retain some duplicated validation and Mono-specific filenames. Their configuration/reference settings are documented accurately rather than presenting every future abstraction as functional.

Future selection should separate pure selection predicates from file I/O, stream tractograms in bounded memory, and use a reference affine to interpret spatial coordinates. Tests should cover endpoints versus passage, reversed streamline orientation, mask boundaries, coordinate mismatches and empty selections before using real results.

Future algorithms should have explicit inputs/outputs and parameter records. Image registration must be a named operation with QC, never an automatic silent fix for incompatible spaces. Existing binary CMC inputs are a baseline choice, not proof that new probability maps should be thresholded identically.

Notebooks are for exploration and demonstration; new reusable functions should live in the package. Slurm scripts only define resources/environment and invoke the CLI. Installed external tools and model weights stay outside Git. No project-wide redistribution license was invented for the supplied code.
