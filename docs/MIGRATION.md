# Repository migration on 22 October 2026

Capstone now has its own `.git/` directory, independent of the parent repository found in the home directory. The parent repository was not edited. No remote was configured or contacted by this setup, and no code/data was published.

The file-by-file move record is [migration_manifest.json](migration_manifest.json). Large files were moved within the same filesystem; they were not loaded into RAM or duplicated. Data move validation uses preserved inode, size and modification time, plus SHA256 for small files. Active source code received only organization/path/launch adaptations; it was not scientifically revalidated.

| Previous location | New location |
| --- | --- |
| `SETHU_AMIR_MACA_DIFFUSION/Mono20221220_Dec_78dir/` | `inputs/Mono20221220_Dec_78dir/` |
| Locally created b0 `.gqi.fz` in that bundle | `outputs/dsi_studio/` |
| Supplied original notebook | Complete original under `inputs/reference/original_notebooks/`; source-only copy under `legacy/supplied/` |
| Supplied preprocessing scripts | `legacy/supplied/preprocessing_scripts/` |
| `tractography_learning/` code and notebook | `src/capstone_mri/`, `scripts/`, `notebooks/` and `docs/` |
| Learning figures, data and prior pilot | `outputs/learning/` and `outputs/tractography/` |
| Mask-provenance scripts/report | `src/capstone_mri/provenance/` and `docs/provenance/` |
| Mask-provenance evidence/figures | `outputs/provenance/` |
| T1 segmentation runner/config | `src/capstone_mri/segmentation/` and `configs/segmentation/` |
| Interrupted segmentation run | `outputs/segmentation/` |
| UNet runtime/model | `tools/unet_studio.app/` and `inputs/models/unet_studio/` |
| Project statement | `inputs/reference/` |
| Viewer/FSL launchers | `scripts/` |

The DSI Studio app, its installer, the `fsl` symlink and the two personal PDFs remain in place but are ignored. This avoids moving an application that may be open and keeps unrelated documents out of project history. Historical records may contain old paths; the move manifest maps them to their current files.

The original preprocessing scripts are unchanged. Original notebook code-cell sources are unchanged in the source-only archive; saved outputs and execution counters were removed only from that tracked copy. Existing supplied data and locally generated outputs remain available but are not committed.

Current status: framework help/plans/configuration, source syntax and lightweight tests are validated. No segmentation, tractography, preprocessing, model download, cluster connection or viewer launch is part of the migration validation. See [SETUP.md](SETUP.md) for the remaining environment and inference work.
