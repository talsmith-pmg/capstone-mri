# Working in this repository

- Keep all MRI data, masks, tractograms, model weights and generated results in the ignored `inputs/` and `outputs/` directories. Do not force-add data or runtime installations to Git.
- Preserve supplied baseline data. New scientific results belong in a separate output/run directory.
- Never execute segmentation inference, tractography, RUMBA fitting or heavy preprocessing on the Mac or a cluster login node. Use an allocated Compute Canada / Alliance Slurm compute job. Do not simulate Slurm environment variables to bypass guards.
- Never install packages into the existing FSL environment. Use a dedicated environment.
- Do not control GUI applications unless the user explicitly asks for computer interaction. Do not open viewers as part of tests.
- Setup validation should use standard-library CLI/help/plan and small framework tests. Do not run analysis to validate organization changes.
- Clearly distinguish existing experimental workflows from placeholders. Pure CSF segmentation, T2 inference, named-bundle identification and executable preprocessing remain deferred. Bounded manipulation of existing tracts is implemented and may run locally; generating tractography remains cluster-only.
- Read `docs/SETUP.md` and `docs/CLI.md` before adapting cluster launch scripts or model interfaces.
