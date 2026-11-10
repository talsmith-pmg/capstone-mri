# Command line reference

Run `python3 scripts/capstone ...` from a source checkout, or `capstone-mri ...` after installing the package. Append `--help` to any command. Help and planning require no MRI libraries. Existing operations print their command/environment plan unless `--execute` is given. An execution failure returns a nonzero exit code.

| Command | Status | Execution |
| --- | --- | --- |
| `paths` | Implemented | Prints resolved project/data locations |
| `init-dirs` | Implemented | Creates ignored directories only |
| `inspect results` | Existing logic migrated | Headers, bounded track sample, orientation preview; `--execute` runs |
| `inspect masks` | Existing logic migrated | Mask/header/provenance audit; `--execute` runs |
| `inspect qc` | Existing logic migrated | Native/diffusion tissue inspection PNGs; `--execute` runs |
| `inspect report` | Existing historical generator migrated | Writes the historical report to ignored outputs; does not investigate new data |
| `tractography pilot` | Existing heavy pilot retained | Fixed Mono filenames, 125 sampled WM voxels; compute job only |
| `tractography run` | Existing cleaned notebook retained | Executes its code cells, including tracking/connectivity; compute job only |
| `segment unet` | Experimental existing T1 adapter | Linux/backend setup and end-to-end model execution unvalidated; compute job only |
| `tractography select` | Placeholder | Help/arguments exist; returns code 2 without reading/writing data |
| `tractography bundle` | Placeholder | Help/arguments exist; returns code 2 without reading/writing data |
| `preprocess plan` | Planning scaffold | Describes required acquisition-specific stages |
| `preprocess run` | Placeholder | Returns code 2; does not run unreviewed examples |

## Subject-independent experimental pipeline

`pipeline prepare`, `pipeline run` and `pipeline track` default to printing a plan;
all take `--config SUBJECT_MANIFEST`, and require a compute allocation with
`--execute`. Prepare/run accept `--subject ID` or zero-based `--index N`.
Track takes `--run PREPARED_RUN` and optionally `--review COMPLETED_REVIEW_JSON`.
The pipeline automatically computes AFNI boundaries from the segmentation labels
before its separate T1-intensity-edge refinement stage. It packages the continuous
segmentation edges, binary boundary mask and cyan-boundary preview.
See [PIPELINE.md](PIPELINE.md) for the input contract, policy choices, outputs and
Slurm array commands. T2-only inference and fODF fitting are not implemented.

## Existing operation examples

```sh
python3 scripts/capstone paths
python3 scripts/capstone inspect results --input-dir inputs/Mono20221220_Dec_78dir
python3 scripts/capstone inspect masks --output-dir outputs/provenance/new_audit
python3 scripts/capstone tractography pilot
python3 scripts/capstone tractography run --seed-stride 100
python3 scripts/capstone segment unet --config configs/segmentation/unet.template.json
python3 scripts/capstone preprocess plan --config configs/preprocessing/template.json
```

The commands above only print plans, except `paths`, which prints paths. Add `--execute` for existing analysis operations when the appropriate environment and execution location are ready. Heavy commands print a Compute Canada / Alliance warning and require Linux, `SLURM_JOB_ID` and `SLURMD_NODENAME`. Do not set these variables manually to simulate a compute allocation.

`tractography run --seed-stride 1 --execute` is the full-seed route through the existing notebook, not a new fitting pipeline. The RUMBA fODF is reused. The supplied original notebook contains an optional RUMBA refit branch, preserved under `legacy/`, but that refitting branch is not exposed as a new validated CLI operation.

`segment unet` accepts `--image`, `--output-dir`, `--config` and `--modality`. Only the pinned T1 adapter is available. T2 is an explicit reserved interface and returns code 2. Segmentation templates are not auto-filled with invented executable hashes or tissue mappings.

## Planned tract selection contract

These examples describe future operations. **They currently return “not implemented.”**

```sh
python3 scripts/capstone tractography select \
  --tractogram inputs/Mono20221220_Dec_78dir/Mono_Dec20_rumba_stps02mm_cmc_78dir_more_iter.trk \
  --reference inputs/Mono20221220_Dec_78dir/b0_Mono20221220_gslider_78dir_dwi.nii.gz \
  --atlas inputs/Mono20221220_Dec_78dir/M132_left_label_in_Mono_Dec_HCP.nii.gz \
  --region-a 1 --region-b 2 --mode endpoints \
  --output outputs/selection/region_1_to_2.trk
```

- `--mode endpoints`: future selection should retain streamlines with endpoints in A and B, accepting either stored orientation.
- `--mode through`: future selection should require intersection with both regions anywhere along the path.
- `--include-mask PATH` and `--exclude-mask PATH`: repeatable mask arguments for future inclusion/exclusion rules. Combination logic and boundary sampling need implementation and tests.
- `--reference`: required to establish spatial meaning; matching array dimensions is not enough.
- Atlas IDs 1 and 2 above are syntax examples, not verified anatomical names.
- “A to B” is not evidence of neural signal direction.

```sh
python3 scripts/capstone tractography bundle \
  --definition configs/bundles/REVIEWED_BUNDLE.json \
  --tractogram inputs/SUBJECT/full.trk \
  --output outputs/bundles/BUNDLE.trk
```

No reviewed bundle definitions exist yet. A named tract requires anatomically justified ROI/exclusion rules; it is not identified automatically by a filename.

## Outputs

### Experimental corrected Mono labels

`python -m capstone_mri.tractography.corrected --config REVIEWED_CONFIG.json`
prints a plan. Add `--execute` only inside an allocated compute job. This separate
runner uses explicitly reviewed corrected labels, rather than the fixed supplied
tissue-mask filenames used by `tractography run`. `--seed-stride 1` is full seed
density; `--max-seeds 1000` supports a bounded cluster pilot.

The configuration must pin `source_labels`, `aligned_labels` and `alignment_audit`
with corresponding `_sha256` fields; provide a 3D diffusion `reference`, `fodf`,
`output_root`, and optional `left_atlas`/`right_atlas`; and contain an explicit
`alignment_review` with `accepted: true` and documented `evidence`. Acceptance
must follow actual anatomical review; matching array shapes is insufficient.
Paths resolve relative to the configuration file. The supported reviewed Mono
mapping is `wm_labels: [1]`, `gm_labels: [2,3,4]`, `excluded_labels: [0,5]`.

WM supplies seeds, GM supplies valid termination, and background/other are
explicitly invalid/excluded. These are hard anatomical labels, not measured
partial-volume fractions. No pure CSF map is inferred. The runner does not
perform registration or silently fall back to supplied baseline masks. Numeric
atlas IDs are retained in connectivity CSVs because anatomical name provenance
remains unverified. Alignment, sphere ordering and anatomical validity remain
scientific QC requirements; this is an experimental workflow.


- Inspection: `outputs/learning/` or `outputs/provenance/`; current preserved tools replace their own generated report/PNG names within the selected output directory. Choose a new `--output-dir` to retain separate inspections.
- Pilot: `outputs/tractography/pilot_JOBID_TIMESTAMP/`.
- Notebook tracking: `outputs/tractography/TIMESTAMP/`.
- Segmentation: `outputs/segmentation/run_TIMESTAMP/`, containing `run.json`, `backend.log`, resources, labels/masks, `summary.json` and `qc.png` on successful completion.
- Slurm/environment logs: `outputs/logs/`.

All outputs are ignored by Git. A successful command is not proof of anatomical alignment or scientific validity; the existing QC and provenance limitations still apply.

### Experimental AFNI-edge refinement of existing T1 labels

```sh
PYTHONPATH=src python -m capstone_mri.segmentation.edge_refine \
  --t1 inputs/SUBJECT/t1.nii.gz --labels outputs/SOURCE/corrected_labels.nii.gz \
  --edges outputs/EDGES/T1_edges.nii.gz --output outputs/segmentation/NEW_RUN
```

Plan/help require only the standard library; add `--execute` only within an
allocated Slurm compute job. Execution needs the inspection dependencies. Omitting
`--edges` runs AFNI `3dedge3 -datum float` on the supplied T1 and requires AFNI on
PATH. Supplied edges must derive from that T1; use `--t1-sha256`,
`--labels-sha256` and `--edges-sha256` to pin reviewed input identity. All inputs
must already share a 3D native-T1 grid; no registration/resampling is hidden.
An existing output directory is refused.

This consumes an existing segmentation; automatic UNet inference is not added.
The supported mapping is WM=1, GM={2,3,4}, background=0, other=5. Experimental
red/black ICM optimizes a binary WM/GM energy with robust Gaussian T1 intensity
costs, an original-label change penalty and six-neighbor, AFNI-edge-weighted
smoothness. Defaults: 1 mm interface band, 10 iterations, prior=1.5,
intensity weight=0.5, smoothness weight=1.0. Pair weights are
`exp(-4*(mean adjacent edge / tissue-positive-edge P95)^2) / neighbor spacing_mm`.
Only original WM/GM voxels within the band can change. Background/other and
interiors are frozen. Newly GM voxels inherit the nearest original GM subtype;
GM subtype boundaries are not independently refined. There is no topology or
anatomical improvement guarantee; this is a reviewable proposal, not a validated
correction or automatic replacement for tractography inputs.

Outputs: integer `segmentation_refined_experimental.nii.gz`, `changed_voxels`,
`refinement_band`, an edge display mask, a comparison PNG and
`segmentation_with_edges_RGB.nii.gz`. The RGB volume is **display only**, with
cyan edges painted over tissue colors; never use it as tissue labels. The display
threshold selects the top 10% of positive edge strengths inside original WM/GM;
refinement uses continuous edges, not this display threshold. `COMPLETED.json`
records input/output hashes, parameters and change counts. Source data stay intact.
