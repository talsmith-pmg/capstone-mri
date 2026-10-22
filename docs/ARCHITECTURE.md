# Framework design

The package shares project paths and an execution boundary while keeping scientific operations in separate modules. The CLI is a thin planner/dispatcher. It lazily launches existing workflows, so viewing help never imports DIPY or starts image processing.

- `paths.py`: checkout, input/output and baseline subject resolution.
- `runtime.py`: common Compute Canada / Alliance warning and allocated-job check.
- `inspection.py`, `provenance/`: preserved local inspection and historical reporting logic.
- `tractography/pilot.py`: preserved sampled-seed PFT workflow.
- `tractography/notebook_run.py`: launches code cells from the existing cleaned notebook; tracking/connectivity calculations remain in that notebook.
- `segmentation/unet_studio.py`: existing experimental external-tool adapter, geometry/mask output and run records.
- `tractography/selection.py`, `io.py`: local streaming selection and reference-aware TRK export; `bundles.py` remains deferred.
- `experiments/`: shared recipes, streaming execution, summaries and comparisons.
- `app/`: loopback FastAPI service, one supervised worker, static browser interface and offscreen FURY adapter.
- `segmentation/tissue_maps.py`: future reviewed tissue-mapping boundary, particularly the unresolved CSF requirement.
- `preprocessing/pipeline.py`: placeholder for a reviewed acquisition-specific pipeline.

The current scope is setup and migration, not a wholesale scientific refactor. Existing modules/notebooks retain some duplicated validation and Mono-specific filenames. Their configuration/reference settings are documented accurately rather than presenting every future abstraction as functional.

Selection separates pure predicates from file I/O, streams tractograms, and uses a reference affine to interpret spatial coordinates. Synthetic tests cover endpoints versus passage, reversed streamline orientation, mask boundaries, coordinate mismatches and empty selections. Full-subject performance and anatomical validation are still outstanding.

Future algorithms should have explicit inputs/outputs and parameter records. Image registration must be a named operation with QC, never an automatic silent fix for incompatible spaces. Existing binary CMC inputs are a baseline choice, not proof that new probability maps should be thresholded identically.

Notebooks are for exploration and demonstration; new reusable functions should live in the package. Slurm scripts only define resources/environment and invoke the CLI. Installed external tools and model weights stay outside Git. No project-wide redistribution license was invented for the supplied code.

The browser app is documented in [TRACT_APP.md](TRACT_APP.md). It has a separate NumPy-2 environment and does not import or run the preserved heavy tracking workflow.
