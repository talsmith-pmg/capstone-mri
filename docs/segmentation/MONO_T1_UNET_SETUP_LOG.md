# Mono T1 UNet-Studio setup and decision log

**Updated:** 2026-10-27

**Status (2026-10-27):** Mono T1 and pretrained model verified on Mac and Narval. Git checkout e94b07a, Python environment, dependency tests, Apptainer configuration inspection, and pinned OCI archive transfer/verification completed. Slurm conversion is pending because Narval compute nodes are unavailable during scheduled maintenance. No SIF or new segmentation masks have been generated.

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

## 3. Historical UNet-Studio runtime — selected and OCI archive verified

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

## 4. Execution progress — October 27, 2026

### 4.1 Repository and Python environment

- Committed and pushed the Narval Apptainer preparation workflow on branch `narval-unet-apptainer-setup`.
- Verified commit: `e94b07ab66af142821b06608c1e778ff03cd3bb3`.
- Transferred complete Git history from Mac to Narval using `git bundle`, because the Narval login node did not have GitHub HTTPS credentials.
- Checked out the commit in detached-HEAD mode at `/scratch/jerzim/capstone-mri`.
- Confirmed a clean Git working tree and preservation of the existing T1 image and pretrained model.
- Created the dedicated Python environment at `/home/jerzim/venvs/capstone-mri-seg` using `python/3.11.5`.
- Installed project dependencies from Alliance's Python wheelhouse.
- Ran the unit tests successfully on Narval: 26 tests total, 25 passed and one expected private-data test skipped. These are not inference-validation tests.

### 4.2 Apptainer configuration

Narval provides Apptainer 1.3.5. The `inspect-conversion` command returned:

- Installation mode: non-setuid (`suid_install: false`).
- Site compressor cache: `400M`.
- Site compressor workers: `10`.
- Selected preparation method: job-local configuration copy.
- Planned compressor cache limit: `8G`.
- Planned compressor workers: `4`.
- Site configuration SHA256: `0defb5e5e9e2e59f4c22507b90fb452e0d378682cda0243004142588c9e0cf56`.

The configuration inspection succeeded. Actual conversion memory consumption remains untested.

### 4.3 OCI archive download, transfer and verification

Downloaded the historical Linux/AMD64 UNet-Studio container on the Mac using `scripts/prepare_unet_narval.py fetch`.

Pinned source:

`docker://docker.io/dsistudio/unetstudio@sha256:f356f3848ffb51d7ccaac6eb65d7df87bbbcdd3c0559595b29fe9f06f368e5f6`

Archive:

`tools/unet-studio-2025-09-05/source.oci.tar`

Compressed layer size: **11.565 GiB**.

The local SHA256 verification passed. The initial `rsync` transfer was interrupted after approximately 68% because of a connection disruption. Transfer resumed successfully with `rsync --partial --append-verify`.

Narval verification command:

```bash
python scripts/prepare_unet_narval.py verify-archive
```

Result:

**Verified OCI archive SHA256:**

`51aa9c73c98226505b1babf71774b892427bcbdeeeb6692c5744c0aa55497ffe`

The original registry image digest and the OCI archive checksum are separate values and must not be interchanged.

### 4.4 Slurm scheduling test and maintenance

Attempted a dry-run submission:

```bash
sbatch --test-only \
  --account=def-amirs_cpu \
  cluster/unet-prepare.sbatch
```

The script requests one node, four CPUs, 32 GiB RAM and two hours.

Result:

`allocation failure: Requested node configuration is not available`

Subsequent inspection using `sinfo` showed nodes in `down$`, `drain$`, and `fail*` states, with no usable `idle` or `mix` nodes. The `$` suffix indicates a maintenance reservation.

This is consistent with Narval's announced electrical maintenance from October 27, 2026, at 5:00 AM until October 30, 2026, at 5:00 PM Eastern Time.

The scheduler failure is consistent with maintenance, but partition eligibility and the complete resource request still require validation after service resumes. The preparation script does not specify an explicit partition.

**No Slurm job was submitted, no SIF conversion occurred, and no inference was executed.**

### 4.5 Remaining work

1. After maintenance, confirm compute-node availability and determine the permitted CPU partition for `def-amirs_cpu`.
2. Repeat `sbatch --test-only` and resolve any remaining scheduling issues without weakening resource safeguards.
3. Submit `cluster/unet-prepare.sbatch` on a compute node for offline OCI-to-SIF conversion.
4. Verify the resulting SIF, inner executable SHA256, CLI startup and adapter preflight (`ready: true`).
5. Run a separate controlled inference job on Mono's original T1.
6. Inspect generated GM/WM masks for anatomical quality and geometry. Diffusion-space registration and pure-CSF handling remain separate tasks.

**Reproducibility note:** New documentation commits pushed to GitHub do not automatically update the detached Narval checkout. Record the Git commit used for each compute job. Keep MRI data, model weights, OCI/SIF images, local configuration and generated outputs out of Git.