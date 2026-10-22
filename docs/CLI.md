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
| `tractography select` | Implemented | Plan by default; `--execute` runs bounded local filtering |
| `tractography compare` | Implemented | Compare completed selections; plan by default |
| `app` | Implemented | Start local browser experiment service |
| `tractography bundle` | Placeholder | Help/arguments exist; returns code 2 without reading/writing data |
| `preprocess plan` | Planning scaffold | Describes required acquisition-specific stages |
| `preprocess run` | Placeholder | Returns code 2; does not run unreviewed examples |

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

## Tract selection contract

Selection is implemented; see [TRACT_APP.md](TRACT_APP.md). Add `--space "SUBJECT diffusion" --confirm-alignment` to declare aligned inputs. `--execute` runs the operation.

```sh
python3 scripts/capstone tractography select \
  --tractogram inputs/Mono20221220_Dec_78dir/Mono_Dec20_rumba_stps02mm_cmc_78dir_more_iter.trk \
  --reference inputs/Mono20221220_Dec_78dir/b0_Mono20221220_gslider_78dir_dwi.nii.gz \
  --atlas inputs/Mono20221220_Dec_78dir/M132_left_label_in_Mono_Dec_HCP.nii.gz \
  --region-a 1 --region-b 2 --mode endpoints \
  --output outputs/selection/region_1_to_2.trk
```

- `--mode endpoints`: selection will retain streamlines with endpoints in A and B, accepting either stored orientation.
- `--mode through`: selection will require intersection with both regions anywhere along the path.
- `--include-mask PATH` and `--exclude-mask PATH`: repeatable mask arguments for inclusion/exclusion rules. All inclusion regions are required; any exclusion hit rejects a route.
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

- Inspection: `outputs/learning/` or `outputs/provenance/`; current preserved tools replace their own generated report/PNG names within the selected output directory. Choose a new `--output-dir` to retain separate inspections.
- Pilot: `outputs/tractography/pilot_JOBID_TIMESTAMP/`.
- Notebook tracking: `outputs/tractography/TIMESTAMP/`.
- Segmentation: `outputs/segmentation/run_TIMESTAMP/`, containing `run.json`, `backend.log`, resources, labels/masks, `summary.json` and `qc.png` on successful completion.
- Slurm/environment logs: `outputs/logs/`.

All outputs are ignored by Git. A successful command is not proof of anatomical alignment or scientific validity; the existing QC and provenance limitations still apply.
