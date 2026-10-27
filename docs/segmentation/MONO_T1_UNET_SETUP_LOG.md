# Mono T1 UNet-Studio setup and decision log

**Updated:** 2026-10-27

**Status:** T1/model staged and both checksums verified on Mac and Narval; container preparation scripts ready for review, conversion and inference pending. No new segmentation has been produced in this setup sequence.

This log continues the [baseline visualization record](MONO_BASELINE_VISUALIZATION.md), without repeating its viewer commands. General setup is in [SETUP.md](../SETUP.md); the earlier unsuccessful Mac inference is recorded in [RECOVERY.txt](RECOVERY.txt).

## 1. Scope and decisions

- Generate experimental tissue labels from Mono's original `Mono20221220_gslider_78dir_t1.nii.gz`, preserving the supplied data and masks.
- Repository reviewed: [talsmith-pmg/capstone-mri](https://github.com/talsmith-pmg/capstone-mri), commit `4c498a8d21489432954a0ccbf3422a5cf3f6f1f9` (local checkout and GitHub `main` matched on 2026-10-27). The [template](../../configs/segmentation/unet.template.json), [adapter](../../src/capstone_mri/segmentation/unet_studio.py) and [Slurm script](../../cluster/segmentation.sbatch) define the current interface.
- Use Narval CPU compute jobs. Inference must run inside an allocated Slurm compute job, never on the Mac or a login node. Use a dedicated Python environment; leave the FSL environment untouched.
- Use `/scratch/jerzim/capstone-mri` for this working setup: the user's quota report showed scratch at `25KB / 20TB` before staging, with a `1000K` file quota. Shared `/project/def-amirs` reported `10TB / 10TB` and a near/over-quota warning, so avoid adding the container there. Scratch is working storage; retain originals and back up needed results elsewhere when capacity is available.
- Keep data, weights, runtime installations and outputs out of Git. Use an ignored `*.local.json` for Narval; leave the tracked template unchanged. New results belong in separate run directories.

## 2. Verified setup

Evidence below is from the user's Narval shell outputs, not a new remote execution by this documentation task.

```sh
module load apptainer
apptainer --version             # apptainer version 1.3.5
echo "$SCRATCH"                # /scratch/jerzim
df -h "$SCRATCH"               # reported ~19T available; not the user quota
command -v diskusage_report
diskusage_report               # quota evidence summarized above

mkdir -p "$SCRATCH/capstone-mri/inputs/Mono20221220_Dec_78dir"
mkdir -p "$SCRATCH/capstone-mri/inputs/models/unet_studio"
ls -lh "$SCRATCH/capstone-mri/inputs/Mono20221220_Dec_78dir/"
ls -lh "$SCRATCH/capstone-mri/inputs/models/unet_studio/"
sha256sum "$SCRATCH/capstone-mri/inputs/models/unet_studio/rhesus.t1w.seg5.net.gz"
```

Confirmed files, relative to `/scratch/jerzim/capstone-mri/`:

| File | Narval `ls -lh` size | Verification |
| --- | --- | --- |
| `inputs/Mono20221220_Dec_78dir/Mono20221220_gslider_78dir_t1.nii.gz` | ~27 MB | SHA256 matched on Mac and Narval (below) |
| `inputs/models/unet_studio/rhesus.t1w.seg5.net.gz` | ~5.3 MB | SHA256 below matched both the local download and Narval copy |

```text
T1:    4b89599f9c12626e2b6a5d55d7711cf94ec589374cfa8d861f8fe829b178e602
Model: 63cb5871b34c5e0e21f7991ad4abce7be8245ad0cfcc3eea1da1ed0007b6bd86
```

The model was downloaded locally from historical upstream revision `311a542b4009cff17f053d49e3091559f3764ca2`, matching the adapter's model pin. Reproduce from the local repository root:

```sh
mkdir -p inputs/models/unet_studio
curl -fL --retry 3 \
  -o inputs/models/unet_studio/rhesus.t1w.seg5.net.gz \
  'https://raw.githubusercontent.com/frankyeh/UNet-Studio-Data/311a542b4009cff17f053d49e3091559f3764ca2/network/rhesus.t1w.seg5.net.gz'
shasum -a 256 inputs/models/unet_studio/rhesus.t1w.seg5.net.gz
```

For transfer reproduction, run from the **Mac repository root** after creating the Narval directories above. These are documented reproduction commands; the original transfer invocation was not recorded. `--ignore-existing` protects already staged files; a hash mismatch requires investigation rather than overwriting:

```sh
rsync -tv --partial --progress --ignore-existing \
  inputs/Mono20221220_Dec_78dir/Mono20221220_gslider_78dir_t1.nii.gz \
  jerzim@narval.alliancecan.ca:/scratch/jerzim/capstone-mri/inputs/Mono20221220_Dec_78dir/
rsync -tv --partial --progress --ignore-existing \
  inputs/models/unet_studio/rhesus.t1w.seg5.net.gz \
  jerzim@narval.alliancecan.ca:/scratch/jerzim/capstone-mri/inputs/models/unet_studio/
shasum -a 256 inputs/Mono20221220_Dec_78dir/Mono20221220_gslider_78dir_t1.nii.gz \
  inputs/models/unet_studio/rhesus.t1w.seg5.net.gz
```

Then on the **Narval login node**, compare both results with the pins above:

```sh
cd /scratch/jerzim/capstone-mri
sha256sum inputs/Mono20221220_Dec_78dir/Mono20221220_gslider_78dir_t1.nii.gz \
  inputs/models/unet_studio/rhesus.t1w.seg5.net.gz
```

Git does not transfer these ignored files. The user has confirmed both Mac/Narval hashes match; this task has not reconnected to Narval.

## 3. Proposed runtime — not downloaded or tested on Narval

Work mode's historical package inspection recommended official `dsistudio/unetstudio:sun-2025-09-05` via Apptainer, pinned to this Linux/AMD64 image digest:

```text
docker://docker.io/dsistudio/unetstudio@sha256:f356f3848ffb51d7ccaac6eb65d7df87bbbcdd3c0559595b29fe9f06f368e5f6
```

Its reported source revision `0e2c0a7` matches the adapter's `packaged-2025-09` contract: `--image`, `--network`, `--device=cpu`, `--output_format=0` and output `T1_RAS.nii.gz.seg.nii.gz` beside the staged input. The inspected February 2026 image used `--source` and `.result.nii.gz`, so substituting it would break the unchanged adapter.

The historical bare Linux ZIP needs external Qt, LibTorch and CUDA-linked runtime libraries even when selecting CPU computation. The container supplies that runtime environment and avoids manually reconstructing those dependencies. This is an installation candidate; library loading, model loading and inference on Narval remain unvalidated. The model is supplied separately.

**2026-10-27, Step 3.3 preparation:** The registry manifest/config were rechecked without downloading image layers: the pin is Linux/AMD64 with 11.565 GiB compressed layers. [Narval policy](https://docs.alliancecan.ca/wiki/Narval/en#Site-specific_policies) prohibits compute-node internet access without an exception. [Alliance's container guidance](https://docs.alliancecan.ca/wiki/Apptainer#Building_images_or_overlays) recommends compute allocations and node-local cache/temp storage for builds.

The earlier direct registry-pull and Lustre build-temp proposal is superseded: fetch a digest-preserving OCI archive on an internet-connected workstation, rsync it to scratch, then convert it **offline in a Slurm compute job** using `$SLURM_TMPDIR`. The final SIF and identity record stay under ignored `tools/unet-studio-2025-09-05/`. Shared `/project/def-amirs` is not used.

Implementation and exact workstation/login/compute commands are in [NARVAL_APPTAINER.md](NARVAL_APPTAINER.md). Preparation scripts, launcher and a Narval example config were added for review; no download, conversion, job submission or inference was performed. The original template remains unchanged. The adapter's memory sampling now includes the backend process group; Slurm remains the overall memory boundary.

The registry digest, OCI transfer checksum, SIF checksum, inner-binary checksum and launcher checksum are separate identities. The inner binary must match prior inspection's `edc349aaab22402905090b5ccb5a5f173e296edc4bc40bda15b68c1bcd14a2a7`; SIF/launcher hashes are generated from the actual files after preparation, not copied from the registry digest.

**2026-10-27, preliminary checks and P2 fixes:** User reports 11 tests passed/1 skipped and clean diff checks before these fixes; Narval provides Apptainer 1.3.5 and Python 3.10.13/3.11.5. `sshare -U -l` verifies CPU account `def-amirs_cpu`. Scratch contains both verified inputs but is not yet a Git checkout; project storage remains near quota.

- SIF execution is anchored in a generated, ignored launcher containing its actual SHA256; the runner pins that executable. Mutable identity metadata cannot substitute a different SIF under the previous config.
- Conversion inspection reads Narval's effective config. For non-setuid 1.3.5, a job-local config sets the supported compressor limits to 8G cache/4 processors. Setuid installations require suitable existing site settings or support intervention; the script fails closed when they are unsafe/unknown. Actual site settings have not yet been returned.
- A conversion receipt precedes SIF publication. Atomic, no-clobber metadata and a `recover` operation resume verified partial setup; conflicting/orphan artifacts are refused.
- A fail-fast environment script verifies the exact module and dedicated virtualenv/interpreter before installation, using absolute interpreter paths independently of FSL. The guide now uses `python/3.11.5` and `def-amirs_cpu`.

Validation after the fixes: 26 tests passed, 1 private-data test skipped; Python/Bash syntax checks and ignore-rule regressions passed. No container download, conversion, job submission or segmentation was performed while implementing these fixes. Commands and recovery rules are in [NARVAL_APPTAINER.md](NARVAL_APPTAINER.md).

## 4. Pending steps

1. Establish/review the Narval checkout and transfer the uncommitted setup files. Use the verified Python 3.11.5 module/CPU account and prepare a dedicated environment; confirm the CPU partition/default and pre-existing `outputs/logs/` directory.
2. Run the read-only conversion inspection and resolve any site-limit prerequisite before the deliberate pinned OCI archive transfer, verification and the offline compute preparation job. Review identity, library/CLI startup results, `sacct` resources and the real adapter preflight (`ready: true`). These checks do not validate model loading.
3. Review the generated ignored `narval.local.json`, then schedule a separate controlled compute-node model-loading/inference test. Starting inference estimates remain 1 CPU, 32 GiB Slurm memory, 24 GiB sampled backend RSS and a 30-minute backend timeout. Use a 1-hour Narval job request; resource needs remain unmeasured.
4. Review labels and geometry. Outputs remain in original structural T1 space; diffusion-space comparison needs reviewed registration/resampling. The historical model is experimental: class 5 is **Others, not pure CSF**.

Append dated outcomes and exact commands as each pending step is completed.

### October 27, 2026 — Narval preparation and OCI download

**Completed:**
- Transferred the Git repository to Narval using a Git bundle, avoiding private GitHub authentication on the cluster.
- Verified matching Git commit `e94b07a` and a clean working tree.
- Created the dedicated Python 3.11.5 environment at `/home/jerzim/venvs/capstone-mri-seg`.
- Installed segmentation dependencies from the Alliance wheelhouse; Python tests passed (25 passed, 1 expected skip).
- Confirmed Apptainer 1.3.5 supports the job-local conversion configuration with 8 GiB compressor cache and 4 workers.
- Downloaded the pinned historical UNet-Studio OCI archive on macOS (`source.oci.tar`, approximately 12 GB), using `scripts/prepare_unet_narval.py fetch`.

**Pending:**
- Verify the local archive checksum.
- Transfer the archive to Narval scratch and run `verify-archive`.
- Convert the OCI archive to SIF in an allocated Slurm compute job.
- Validate UNet-Studio startup, then test Mono T1 segmentation.

**Note:** No inference has been performed and no new GM/WM masks have been generated.