> Reorganized on 22 October 2026. Historical findings retain their original investigation dates. Current setup and execution status: [SETUP.md](SETUP.md).

# Technical reference

Notes from the initial inspection. These are reference notes, not exercises.

## Workflow

1. **Preprocessed DWI + bvals/bvecs:** supplied diffusion measurements and gradient information.
2. **RUMBA orientation estimation:** produces an fODF describing possible fibre directions.
3. **Tissue-guided probabilistic particle-filtering tracking:** uses the fODF and tissue maps to generate paths.
4. **TRK:** stores the reconstructed streamlines.
5. **Atlas endpoint counts / density map:** summarize connections and where tracks pass.
6. **Visualization:** inspect anatomy, paths and summaries.

The supplied 600-iteration 362-direction fODF lets us skip orientation fitting as well as preprocessing for the first tracking reproduction. DWI has 78 volumes; the folder name is not proof that every volume is diffusion weighted. bvals describe weighting; bvecs describe measurement directions. Gradient checks are needed if orientation fitting is revisited.

## Findings

Both TRKs exist: original **289,463 tracks**, more_iter **335,281 tracks**. Names do not establish exact provenance.

362-direction fODF float64 size is 11.213 GB / 10.443 GiB. The 181-direction variant is 5.222 GiB and the 724-direction variant 20.886 GiB. None is suitable for this Mac's heavy analysis.

The b0, aligned tissue maps and hemisphere atlases share headers/grid. Both hemisphere atlases have integer values 0..29. Region-name mapping still needs provenance verification.

WM, GM and CSF maps are binary 0/1, rather than smoothly varying partial-volume probabilities. The notebook uses them as CMC inputs. Preserve that choice for baseline reproduction, but confirm with the supervisor that these are intended inputs; DIPY CMC expects partial-volume maps. No map replacement or new segmentation has been performed.

## Missing/uncertain

DIPY is absent from FSL Python. Other checked libraries are present there, but that is not a dedicated analysis environment. Heavy cells require a separate Alliance environment and API compatibility verification. No packages were installed into FSL.

Tracer file `flne_matrix_annotated_29_29.csv` is absent. Atlas ID/name documentation, original software versions, sphere vertex provenance and original random seed are not supplied. A .h5 track grouping and `left_hem_SC.png` exist but are not proof of the full notebook's execution history.

The optional `peaks.nii.gz` is absent; existing peaks_dir/val/ind, shm, gfa and `peaks.pam5` are present. Peak regeneration is not required for the baseline tracking route.

Original notebook problems: absolute Linux/Windows paths; right-label destination equals its input (overwrite); duplicated peak extraction; undefined `M_new`; blank cells; extra memory-heavy imports and DWI loads; outputs in input directory; flawed column-wise Cohen-d; correlations with diagonal zeros and duplicate symmetric entries; wrong colorbar reference. Clean companion removes these paths and statistics and writes fresh run directories.

## Runnable companion

`Mono_tractography_clean.ipynb` has a tested local header-inspection cell and guarded cluster tracking/connectivity cells. Notebook schema and Python syntax validated. Heavy cells have NOT been executed: DIPY, cluster environment and original sphere provenance remain unverified. It uses notebook tracking parameters and random seed 42, with a default seed-subsampled pilot. Full density needs `MONO_SEED_STRIDE=1`. Exact original tracks cannot be promised.

No preprocessing, registration, RUMBA refitting or duplicated peak fitting is included. Reuse supplied results first. Density maps count streamline visits per voxel; atlas matrices count endpoint pairs. Neither is an axon count. Tracking is undirected; tracer results may be directed and differently normalized.

## Alliance plan, pending cluster identification

CCDB is an account portal, not a cluster hostname. Determine which cluster and Slurm account/allocation are available before configuring modules, transfer locations, time/memory or jobs. Use compute nodes for heavy work; keep login-node work lightweight. Start with a small seed pilot, record peak RSS and runtime, then choose full-run resources. 48–64 GiB is only an initial planning estimate; no job has been submitted. Return small TRKs/matrices/maps to the Mac for visualization. Do not assume a GPU is needed.

## Later experiments (assistant suggestions, not supervisor instructions)

First quantify random-seed variation. Then vary one parameter: turning angle 20/30/40 degrees or seed density 1/2. Keep masks, fODF and all other settings fixed. Observe endpoints, lengths, accepted paths and normalized matrix stability. More streamlines does not establish accuracy. Confirm tissue inputs and atlas mapping before interpreting connectivity biologically.

## References consulted

- [DIPY tracking documentation](https://docs.dipy.org/stable/reference/dipy.tracking.html)
- [Alliance available software](https://docs.alliancecan.ca/wiki/Available_software)
