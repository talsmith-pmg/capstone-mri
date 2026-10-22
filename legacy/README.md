# Preserved original code

These files document earlier workflows; they are not validated turnkey commands.

- `supplied/Rumba_macaque_78dir.ipynb` preserves the supplied original notebook's source cells. Saved outputs/execution counts are stripped from the tracked copy; the full original is under ignored `inputs/reference/original_notebooks/`.
- `supplied/preprocessing_scripts/` preserves all three supplied preprocessing examples unchanged. They use different acquisition paths and contain issues described in `docs/PREPROCESSING.md`.
- `previous_pilot.sbatch` preserves the earlier cluster-launch example. The current templates live in `cluster/`.

**Any segmentation, tractography, RUMBA fitting or heavy preprocessing belongs on Compute Canada / Alliance compute nodes. Do not use Run All on the original notebook on the Mac.** The original notebook contains hard-coded paths and no modern compute guard; use the guarded CLI/notebook launch routes for current work. Never run these files simply because they are preserved here.
