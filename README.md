# Macaque MRI Capstone

A Python package and command-line framework for inspecting macaque MRI, running the existing tractography and experimental segmentation workflows, and adding future tract-selection operations.

**Heavy computation belongs on Compute Canada / Alliance compute nodes. Do not run segmentation inference or generate new tractography on this 8 GB Mac or on cluster login nodes.** The CLI defaults to printing a plan. Heavy execution requires `--execute` and an allocated Linux Slurm compute-node job.

Start with [the setup guide](docs/SETUP.md), then read [the CLI reference](docs/CLI.md) and [data organization](docs/DATA.md).

```text
src/capstone_mri/    Package: CLI, shared paths, existing workflows, future operations
configs/            Tracked configuration templates; *.local.json files are ignored
cluster/            Compute Canada / Alliance Slurm launch templates
notebooks/          Cleaned tracking/connectivity notebook
scripts/            Source-checkout CLI, notebook builder, optional viewer launchers
legacy/             Supplied original notebook code and preprocessing examples
inputs/             ALL contents ignored: supplied scans, baseline maps/tracks, models
outputs/            ALL contents ignored: results, logs, QC and archived investigations
docs/               Setup, CLI, architecture, preprocessing and historical findings
tests/              Lightweight framework tests; no MRI inference or tractography
```

The supplied Mono bundle stays together under `inputs/Mono20221220_Dec_78dir/`, including results supplied with the scans. Locally generated results moved to `outputs/`. No large image data was duplicated during reorganization. Installed applications and personal PDFs remain untracked; see [the migration notes](docs/MIGRATION.md).

## Start without installing anything

Python 3.10 or newer can show help and plans without importing MRI libraries:

```sh
python3 scripts/capstone --help
python3 scripts/capstone paths
python3 scripts/capstone tractography pilot
python3 scripts/capstone segment unet
python3 scripts/capstone preprocess plan
```

These commands do not run analysis, open viewers, install dependencies, connect to a cluster or submit jobs.

## Tract experiment app

The feature branch adds a local browser interface with FURY image previews, optional 3D brain and mask surfaces with opacity controls, region/mask filtering, saved recipes, density maps and comparisons. See [the application guide](docs/TRACT_APP.md) for its separate environment and launch command. No full-subject benchmark or anatomical validation has been performed.

## Implementation status

| Area | Current state |
| --- | --- |
| MRI/tract inspection and mask QC | Existing scripts migrated to package modules; not rerun during setup |
| Tractography pilot | Existing 125-WM-voxel/1,000-seed tracking code retained; supplied pilot result archived |
| Tracking and connectivity | Existing cleaned notebook retained; CLI launches its code cells with the same computation guards |
| Segmentation | Existing experimental UNet-Studio T1 adapter retained; end-to-end inference remains unvalidated after the interrupted Mac test |
| Pure CSF segmentation and T2 inference | Not implemented/validated; the pinned model's “others” class is not pure CSF |
| Tract selection and comparisons | Region/mask selection, filters, recipes and comparisons implemented; named anatomical bundle identification deferred |
| Preprocessing | Acquisition template and planning command; supplied examples preserved, not presented as a runnable Mono pipeline |

Repository setup adds organization and launch interfaces, not new scientific algorithms or evidence that old results are anatomically correct. No heavy computation was executed during setup.
