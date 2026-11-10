# Experimental MRI pipeline

This branch packages the workflow developed on Mono into subject-independent
stages. It processes an existing sampled RUMBA fODF and native T1 through tissue
segmentation, AFNI segmentation boundaries and T1 edges, constrained WM/GM refinement, ANTs registration, PFT
tractography and deliverable packaging. It can process a manifest sequentially or
one subject per Slurm array task. It does not watch an upload folder or submit
jobs automatically.

The component registration, AFNI, refinement and tracking workflows have been
run on Mono. The new combined orchestrator is verified with framework tests and
mocked stage integration, not a new scientific end-to-end run. In particular,
the Linux UNet-Studio inference backend is still experimental and unvalidated.
Using provided labels reproduces how the supplied corrected segmentation entered
our successful run. Automatically generated or refined labels require scientific
review before being treated as reliable results.

## Input contract

Create a copy of `configs/pipeline/subjects.template.json` named
`configs/pipeline/subjects.local.json`. All file paths resolve relative to the
manifest, including those inside each subject. Adapter configuration paths inside
that adapter's JSON still resolve relative to the adapter JSON.

Each subject needs:

- A unique `id` consisting of letters, digits, `_` or `-`, and a native 3D T1.
- A nonnegative, sampled RUMBA fODF NIfTI of shape `(X,Y,Z,N)`. Raw diffusion MRI,
  spherical-harmonic coefficients and RUMBA fitting are outside this interface.
- A final 3D diffusion reference, normally b0, matching the fODF's spatial grid.
- An `N x 3` plain-text file of unit direction vectors, in exactly the fODF's last
  dimension order, expressed in voxel coordinates. Record the export provenance
  in `ordering_evidence` and declare `sphere_type` as `hemisphere` (our Mono
  convention) or `sphere`. Antipodal duplicates in hemisphere input are refused
  instead of silently dropping/reordering fODF samples. Direction count alone cannot verify ordering. No
  hardcoded Mono sphere is silently substituted by this pipeline.
- A structural T1 already in the final diffusion grid, `registration.target_t1`.
  The registration reproduces the successful native-T1 to diffusion-space-T1
  method. An fODF plus native T1 alone is insufficient for this tested method;
  creating that reference or directly registering T1 to b0 is not implemented.
- Either `segmentation: {"mode":"provided", "labels":"PATH"}` with native-T1
  integer labels, or `{"mode":"unet", "config":"PATH"}` with a pinned compatible
  Linux executable and historical rhesus T1 model. The pipeline overrides the
  adapter's T1 and output paths for each subject. Never use the Mac executable
  on Linux. The model mapping is WM=1, cortical GM=2, cerebellar GM=3,
  subcortical GM=4, background=0, other=5. Class 5 is not pure CSF.

`t2` is optional companion data: remove its template entry if absent. Its identity
and geometry are recorded, but it is not fed to the T1 model, used for refinement
or registered implicitly. **T2-only inference is not supported.** Optional
`tracking.left_atlas` and `right_atlas` must already match diffusion space;
connectivity retains numeric IDs without inventing anatomical names.

Use only data acquired/prepared for the same subject/session and coordinate
conventions. Grid matching does not establish anatomical correspondence.

## What each stage does

1. Copy provided labels into the new run, or stage native T1 for the pinned UNet
   adapter, run inference and restore labels to the native voxel grid.
2. Run AFNI `3dedge3` on the segmentation label image itself, immediately after
   inference or copying provided labels. Stage a float32 copy preserving the exact
   0–5 labels and use `-scale_floats 1000` to avoid small-range truncation; AFNI
   reverses the scaling in its output. Save continuous boundary strengths, an
   `edges > 0` mask and a segmentation-with-cyan-boundaries preview. This highlights
   all label transitions, including background/other. It does not modify tissue
   labels, and edge magnitudes depend on category encoding rather than anatomical
   confidence. These segmentation boundaries are separate from T1 intensity edges.
3. Run `3dedge3 -datum float` on that subject's native T1, without added smoothing
   or an automatic brain mask. Keep the full continuous edge strengths.
4. Apply the experimental binary WM/GM energy described in the CLI reference.
   The default 1 mm interface band and original-label penalty constrain changes.
   Background/other and interiors stay fixed. GM subtypes are inherited from the
   nearest original GM when a WM voxel becomes GM. This does not independently
   refine boundaries between GM subtypes or guarantee preserved topology.
   Refinement must converge within the configured iteration limit (default 50).
5. Run ANTs rigid + affine + SyN registration to the diffusion-space structural
   target, then warp the **refined integer labels** with nearest-neighbor
   interpolation, forward nonlinear warp then affine. Do not warp the RGB display
   image for tissue classification. Geometric QC checks grid identity, positive
   affine determinant and finite positive deformation Jacobians in WM/GM. A
   registered/target structural correlation of at least 0.8 is also required.
   Save anatomical and b0 label overlays; numerical QC is not anatomical truth.
6. Apply the configured review policy and pin source/refined/aligned/audit hashes.
7. Seed from aligned refined WM and stop using GM and excluded/background maps.
   Reuse the supplied fODF; no RUMBA refit or original baseline tissue mask is
   substituted. Defaults reproduce the successful tracking settings: full seed
   density (8 seeds per WM voxel), 0.2 mm step, 30 degree angle, 15 particles,
   `max_cross=3`, `maxlen=200`, backtracking/front distances 1/0.5 mm, seed 42,
   `return_all=False`. The historical maximum step count limits track length to
   about 40 mm; “full” means all WM seeds, not all possible long bundles.
8. Write TRK, density, optional numeric connectivity, separate display overlays,
   change maps, QC, metadata and a checked ZIP. Empty tracking fails the run.

## Run without processing MRI

```sh
python3 scripts/capstone pipeline run --config configs/pipeline/subjects.local.json
python3 scripts/capstone pipeline prepare --config configs/pipeline/subjects.local.json --subject SUBJECT_SESSION
```

These validate configuration and print plans. They do not read MRI volumes,
install packages, submit Slurm jobs, infer segmentation or track streamlines.

## Allocate compute on Rorqual

Use a dedicated environment with `python -m pip install -e '.[pipeline]'`, following
Alliance package/wheelhouse rules. Do not change the existing FSL environment.
Load compatible Python, AFNI and ANTs modules before submitting; module versions
used in the component runs were Python 3.11.5, AFNI 26.0.09 and ANTs 2.6.5.
These are provenance, not assumptions for every future cluster deployment.
Source the dedicated Python environment after module loading. No installers or
model weights are tracked in Git.

From the cluster checkout root:

```sh
mkdir -p outputs/logs
export CAPSTONE_ENV=/YOUR/DEDICATED/ENV
export CAPSTONE_PIPELINE_CONFIG="$PWD/configs/pipeline/subjects.local.json"
# Replace ACCOUNT with a verified Slurm account:
sbatch --account=ACCOUNT cluster/pipeline.sbatch
# For three subjects, one per task (adjust the range to the actual manifest):
sbatch --account=ACCOUNT --array=0-2 cluster/pipeline.sbatch
```

The script requests 64 GiB, 2 CPUs and four hours as starting estimates. Our Mono
full corrected-label tracking used about 22.6 GiB; new inputs can need much more.
All scientific execution is guarded by a real allocated Linux Slurm job. Logs
must exist before submission because Slurm opens them before the script body.
The array index is zero-based. Omit `--array` to process all manifest subjects
sequentially. `CAPSTONE_PIPELINE_SUBJECT=ID` selects one subject without an array.

## Review policies and prepared runs

For a manual review checkpoint, set `"review_policy":"manual"`. `pipeline run` then prepares
segmentation, refinement and registration and records `awaiting_review`; it does
not claim full completion. Inspect `edge_refinement/comparison.png`,
`alignment/qc.png`, `alignment/reference_qc/qc.png` and the alignment audit.
The label-boundary preview is `segmentation_boundaries/segmentation_edges_preview.png`.
Copy the run's `review.template.json` to a review file, set `accepted:true` and
record actual review evidence without changing its subject/config/output hashes.
Then submit a tracking-only compute job:

```sh
export CAPSTONE_PIPELINE_OPERATION=track
export CAPSTONE_PIPELINE_RUN=/PATH/TO/outputs/pipeline/ID/run_TIMESTAMP
export CAPSTONE_PIPELINE_REVIEW=/PATH/TO/completed-review.json
sbatch --account=ACCOUNT cluster/pipeline.sbatch
```

The main template explicitly selects `"review_policy":"automatic_experimental"`
for the requested end-to-end automation. With this policy, `pipeline run`
then executes all stages after convergence and numerical registration QC pass.
The record says this is automatic eligibility for experimental tracking, not
human anatomical review, validated improvement or clinical approval. An automatic
run's completion does not establish segmentation or tractography accuracy.
If the policy field is omitted, configuration loading defaults to manual review.
`pipeline prepare` always stops at the review checkpoint regardless of policy.

Do not change the configuration, source code or inputs between preparation and
tracking. Hash mismatches are refused. Failed runs keep their logs and partial
outputs with `status:failed` and no top-level `COMPLETED.json`; start a fresh run
rather than silently reusing partial scientific results. Existing completed runs
are never overwritten. Changing policy requires a new prepared run.

## Deliverables and provenance

All results go under `outputs/pipeline/ID/run_TIMESTAMP/`:

- `segmentation_boundaries/segmentation_edges.nii.gz`: continuous AFNI edges
  computed from the initial segmentation labels, in native T1 space.
- `segmentation_boundaries/segmentation_edges_mask.nii.gz`: binary boundary mask.
- `segmentation_boundaries/segmentation_edges_preview.png`: segmentation with cyan
  label boundaries, with source/command/scaling/output hashes in `COMPLETED.json`.
  These volumes and the preview are included in `deliverables.zip`.
- `edge_refinement/segmentation_refined_experimental.nii.gz`: proposed tissue labels.
- `edge_refinement/T1_edges.nii.gz`: full continuous AFNI edge strengths.
- `edge_refinement/segmentation_with_edges_RGB.nii.gz`: tissue colors with cyan
  edges imposed, **for display only**. The top 10% of positive edges within the
  original WM/GM supply the display outline; refinement uses continuous strengths.
- `edge_refinement/changed_voxels.nii.gz`, refinement band and comparison PNG.
- `alignment/refined_labels_dwi.nii.gz`, transforms, deformation QC and overlays.
- `tractography/corrected_JOB_TIMESTAMP/tractography.trk`, density and tissue masks.
- `run.json`, resolved configuration, a `code/` source snapshot, package/software versions, review record,
  input/processing artifact hashes and command logs.
- `deliverables.zip` with compact review/tracking outputs, `package_manifest.json`
  and `package.json` with the ZIP's checksum. Large source MRI/fODF, full continuous
  T1-intensity edges and nonlinear fields stay in the run/input storage, with paths/hashes in
  metadata; the ZIP is not a self-contained recomputation archive.
- `COMPLETED.json` written only after tracking and ZIP integrity validation succeed.

Native labels/edges and diffusion-space tracks deliberately retain their respective
spaces. Use the matching reference when viewing them. No viewers launch as tests,
no data or runtime installations enter Git, and supplied baselines remain intact.

## Primary tool references

- AFNI `3dedge3`: https://afni.nimh.nih.gov/pub/dist/doc/htmldoc/programs/alpha/3dedge3_sphx.html
- ANTs SyNQuick interface: https://github.com/ANTsX/ANTs/blob/main/Scripts/antsRegistrationSyNQuick.sh
- DIPY 1.10 sphere construction: https://github.com/dipy/dipy/blob/1.10.0/dipy/core/sphere.py

The custom edge-weighted refinement is our experimental algorithm, not a built-in
AFNI correction routine. These tool references do not validate the combined pipeline.
