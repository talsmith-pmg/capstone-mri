# Narval: pinned UNet-Studio preparation

**Status as of 2026-10-27:** The committed preparation code (`e94b07a`), dedicated Python environment, and verified T1/model are on Narval. The pinned OCI archive has been downloaded, transferred and verified. SIF conversion, container startup, model loading and inference remain pending; no new masks exist. See the [setup/decision log](MONO_T1_UNET_SETUP_LOG.md#4-execution-progress--october-27-2026) for current execution status and scheduling evidence.

This guide describes reproduction from committed code. Examples use `jerzim`'s paths/account; teammates must substitute their own authorized login, scratch/home paths and Slurm association. Keep new files off the near-full `/project/def-amirs` allocation.

## Decisions and verified policy

[Narval's site policy](https://docs.alliancecan.ca/wiki/Narval/en#Site-specific_policies) prohibits compute-node internet access without a support exception. Therefore direct registry pulls on compute nodes are not the default route. [Alliance's Apptainer guidance](https://docs.alliancecan.ca/wiki/Apptainer#Building_images_or_overlays) recommends compute allocations and non-networked cache/build temp storage. Its generic scratch example is not the choice here: Narval scratch is Lustre.

Use this two-stage route, with no network exception required:

1. On an internet-connected workstation, **skopeo** copies the pinned, compressed OCI blobs into an archive without running or unpacking the application. Transfer the archive to Narval scratch.
2. In a Slurm compute job, Apptainer 1.3.5 converts the local archive offline using node-local `$SLURM_TMPDIR`; copy the checked SIF to scratch for reuse.

This is supported by [Apptainer 1.3.5's OCI archive implementation](https://github.com/apptainer/apptainer/blob/v1.3.5/internal/pkg/build/sources/conveyorPacker_oci.go) and [skopeo's digest-preserving copy](https://github.com/containers/skopeo/blob/main/docs/skopeo-copy.1.md). No Docker daemon, root, fakeroot, GPU or recipe rebuild is needed. If skopeo is unavailable on the workstation, install it there or ask support for an approved transfer/build host; do not fall back to login-node conversion.

The registry manifest/config were rechecked using small metadata requests: Linux/AMD64, 11.565 GiB of compressed layers. The historical inner executable hash is still a prior inspection result, to be verified after conversion. Startup and model compatibility on Narval remain untested.

| Identity | Meaning / location |
| --- | --- |
| Registry manifest | `sha256:f356f3848ffb51d7ccaac6eb65d7df87bbbcdd3c0559595b29fe9f06f368e5f6`; immutable image selection |
| OCI archive SHA256 | Computed after fetch, saved as `source.oci.tar.sha256`, checked after transfer; not the registry digest |
| SIF SHA256 | Computed after conversion and scratch-copy verification; conversion outputs need their own pin |
| Inner executable SHA256 | Must equal `edc349aaab22402905090b5ccb5a5f173e296edc4bc40bda15b68c1bcd14a2a7` |
| Generated launcher SHA256 | Hash of `tools/unet-studio-2025-09-05/unet-apptainer`; becomes the runner's `executable_sha256` |
| Launcher template SHA256 | Hash of tracked `scripts/unet-apptainer`; recorded separately as `launcher_template_sha256` |

A durable `tools/unet-studio-2025-09-05/conversion.json` receipt records the validated SIF hash, archive hash, inner hash, source, conversion limits, tool version and job before the final SIF is published. Metadata uses atomic, no-clobber writes under a preparation lock. Final `identity.json` additionally records the generated launcher hash; `narval.local.json` embeds it for run provenance.

The tracked `scripts/unet-apptainer` is a template, not the runtime executable. Preparation generates ignored `tools/unet-studio-2025-09-05/unet-apptainer` with the SIF SHA256 and project root embedded in its code. The adapter pins this executable's checksum. Runtime compares the SIF with that embedded pin, **not mutable identity.json**: changing the SIF and its sidecar cannot preserve the previous executable/config pin. No runtime checksum is invented in the example.

## A. Committed code transfer and prerequisite checks

The actual transfer used a **Git bundle** because the Narval login node lacked GitHub HTTPS credentials. A bundle carries committed Git history, not ignored data or uncommitted edits. Narval was checked out at `e94b07ab66af142821b06608c1e778ff03cd3bb3` in detached-HEAD mode. Later commits do not automatically update that checkout.

For a clean workstation checkout, first clone the feature branch using your normal GitHub authentication:

```sh
git clone --branch narval-unet-apptainer-setup \
  https://github.com/talsmith-pmg/capstone-mri.git capstone-mri
cd capstone-mri
```

**Mac/workstation, from the repository root:** after the intended corrections are committed, confirm a clean checkout and record the full approved commit SHA printed below. The following are reproducible equivalents of the bundle transfer; do not overlay individual source files onto an older checkout.

```sh
git switch narval-unet-apptainer-setup &&
  test -z "$(git status --porcelain)" &&
  git rev-parse HEAD &&
  git bundle create /tmp/capstone-mri-narval.bundle narval-unet-apptainer-setup &&
  git bundle verify /tmp/capstone-mri-narval.bundle &&
  rsync -tv --partial --progress /tmp/capstone-mri-narval.bundle \
    jerzim@narval.alliancecan.ca:/scratch/jerzim/capstone-mri-narval.bundle
```

**Narval login node:** set `CAPSTONE_CODE_REVISION` to that approved full commit SHA in this session. The code below handles a first checkout into a directory that may already contain staged inputs, or an update of a clean existing checkout. It stops on local changes or checkout conflicts; it does not reset or force checkout.

```sh
(
set -eu
: "${CAPSTONE_CODE_REVISION:?Set to the approved full commit SHA printed on the workstation}"
export CAPSTONE_ROOT=/scratch/jerzim/capstone-mri
bundle=/scratch/jerzim/capstone-mri-narval.bundle
mkdir -p "$CAPSTONE_ROOT"
cd "$CAPSTONE_ROOT"
if test -e .git; then
    test -z "$(git status --porcelain)" || { echo 'Inspect local changes before updating.' >&2; exit 1; }
else
    git init
fi
git bundle verify "$bundle"
git fetch "$bundle" \
  refs/heads/narval-unet-apptainer-setup:refs/remotes/bundle/narval-unet-apptainer-setup
git merge-base --is-ancestor "$CAPSTONE_CODE_REVISION" refs/remotes/bundle/narval-unet-apptainer-setup
git switch --detach "$CAPSTONE_CODE_REVISION"
git rev-parse HEAD
git status --short
mkdir -p outputs/logs tools/unet-studio-2025-09-05
)
```

Repeat the bundle transfer for subsequent committed updates, inspecting both revisions first. Record the full commit used for each job and rerun the tests after code changes. Inputs, model weights, OCI/SIF images, generated launchers, local configuration and outputs remain separate from Git. For input staging and `rsync` reproduction commands, follow the [setup log](MONO_T1_UNET_SETUP_LOG.md#2-verified-setup); a clean code checkout alone does not contain MRI data or model weights.

**Narval login-node prerequisite checks:**

```sh
cd /scratch/jerzim/capstone-mri
module load apptainer
apptainer --version
module spider python
sshare -U -l
sinfo -o '%P %a %l %D'
diskusage_report
```

The user verified Python modules `python/3.10.13` and `python/3.11.5`, Apptainer 1.3.5 and CPU account `def-amirs_cpu`. The environment below was successfully installed with Python 3.11.5 from Alliance's wheelhouse. Confirm an available, permitted CPU partition/default before submission; the candidate `cpubase_bycore_b1` is not yet confirmed for the complete request. The setup log records the maintenance-related scheduling failure.

## B. Python environment: login-node setup, no analysis

### First-time environment creation only

Use the verified module `python/3.11.5`. The **child-process** setup script uses `set -euo pipefail`, checks module load success, verifies the standalone module interpreter comes from CVMFS with the requested version, and verifies the new virtualenv's interpreter/base before its first pip command. It refuses existing environments and restricts the target to `$HOME/venvs`; it never falls back to the caller's active Python. Do not source the setup script or rerun it for the environment already created on Narval.

```sh
cd /scratch/jerzim/capstone-mri
export CAPSTONE_ROOT="$PWD"
export CAPSTONE_PYTHON_MODULE=python/3.11.5
export CAPSTONE_ENV="$HOME/venvs/capstone-mri-seg"
bash scripts/setup-narval-env.sh &&
  module load "$CAPSTONE_PYTHON_MODULE" apptainer &&
  source "$CAPSTONE_ENV/bin/activate" &&
  python -B -m unittest discover -s tests -v
```

The `&&` chain stops activation/tests if setup fails. Package operations use the new virtualenv's absolute Python path with `-I` and Alliance's `--no-index` wheelhouse. If creation or installation fails, inspect the incomplete dedicated directory; do not rerun against an existing environment or install into FSL. No host PyTorch/DIPY is needed. [Alliance Python guidance](https://docs.alliancecan.ca/wiki/Python#Creating_and_using_a_virtual_environment).

### Reactivate an existing environment

For the environment already created on Narval, or a new login session, load the same modules and reactivate it without reinstalling:

```sh
cd /scratch/jerzim/capstone-mri
export CAPSTONE_ROOT="$PWD"
export CAPSTONE_PYTHON_MODULE=python/3.11.5
export CAPSTONE_ENV="$HOME/venvs/capstone-mri-seg"
module load "$CAPSTONE_PYTHON_MODULE" apptainer &&
  source "$CAPSTONE_ENV/bin/activate" &&
  "$CAPSTONE_ENV/bin/python" -I -c 'import os, sys; from pathlib import Path; assert sys.version_info[:3] == (3, 11, 5); assert Path(sys.prefix).resolve() == Path(os.environ["CAPSTONE_ENV"]).resolve(); print(sys.executable)' &&
  "$CAPSTONE_ENV/bin/python" -I -m pip check &&
  python -B -m unittest discover -s tests -v
```

**Before conversion**, inspect Narval's installed settings; this reads configuration only and starts no container:

```sh
python scripts/prepare_unet_narval.py inspect-conversion
```

Apptainer **1.3.5** supports `mksquashfs mem` and `mksquashfs procs` configuration directives; it has no `--mksquashfs-args` build option. The script records the effective configuration path/hash and site settings from `apptainer buildcfg` and the installed config. With a **non-setuid** installation it preserves the site config in a temporary job-local copy, changing only these directives to **8G cache / 4 processors**, and supplies it through the supported global `--config` option. With a **setuid** installation 1.3.5 prohibits a non-root custom config: existing site settings must explicitly specify memory <=8G and 1–4 processors, or inspection/build stops. If that branch fails, obtain support-approved limits before downloading/submitting; no override or increased allocation is guessed.

These are compressor cache/worker limits, not a promise that the complete conversion fits 32 GiB. Slurm remains the job memory boundary; actual tool versions, compression behavior and peak usage still need a compute-node test. [1.3 configuration directives](https://apptainer.org/docs/admin/1.3/configfiles.html), [1.3.5 custom-config restriction](https://github.com/apptainer/apptainer/blob/v1.3.5/cmd/internal/cli/apptainer.go), [1.3.5 compressor argument construction](https://github.com/apptainer/apptainer/blob/v1.3.5/internal/pkg/build/build.go).

Narval inspection has already confirmed a non-setuid installation, so the job-local configuration route is selected. Recheck after an installation/module change.

## C. OCI acquisition, transfer and verification

**Completed for the current setup:** the pinned archive was downloaded on the Mac, transferred and verified on Narval. Its transfer checksum is `51aa9c73c98226505b1babf71774b892427bcbdeeeb6692c5744c0aa55497ffe`. Reuse this archive; do not repeat acquisition on the existing setup. Conversion and inference have not run.

**First-time reproduction, Mac/workstation only:** allow at least 30 GiB free for archive plus transfer temporary files. `skopeo` is a prerequisite; on a Mac with Homebrew, `brew install skopeo` installs it outside FSL. The following fetch downloads ~11.57 GiB. Run it only when deliberately acquiring a new copy and after the conversion prerequisites pass:

```sh
python3 scripts/prepare_unet_narval.py fetch
rsync -tv --partial --progress \
  tools/unet-studio-2025-09-05/source.oci.tar \
  tools/unet-studio-2025-09-05/source.oci.tar.sha256 \
  jerzim@narval.alliancecan.ca:/scratch/jerzim/capstone-mri/tools/unet-studio-2025-09-05/
```

The fetch uses `skopeo --override-os linux --override-arch amd64 copy --preserve-digests` with the full pinned digest; it validates the archive manifest/platform before writing its checksum. It refuses to replace an existing archive. Narval permits rsync/scp at `narval.alliancecan.ca`. No conversion runs on either login node or workstation. The actual transfer was interrupted and resumed with `--partial --append-verify` (requires an rsync version supporting that option); always verify after transfer or resumption.

**Narval login node after transfer** (checksum reads only):

```sh
cd /scratch/jerzim/capstone-mri
source "$CAPSTONE_ENV/bin/activate"
python scripts/prepare_unet_narval.py verify-archive
```

The verifier requires a 64-character hexadecimal SHA256 token in the sidecar, checks the complete archive hash, then validates the pinned manifest/configuration and Linux/AMD64 platform. Empty/malformed sidecars or mismatches stop verification. A separately recreated OCI archive may have a different archive checksum; use its own generated sidecar and the same registry pin. These checks do not establish container startup or model compatibility.

## D. Later compute preparation: submits a job, no inference

Do not submit until A–C pass. Confirm the account/partition and load the same Python/Apptainer modules. The template requests 4 CPUs, 32 GiB and 2 hours; total resource needs remain estimates. The build refuses allocations below 4 CPUs/32 GiB and enforces the compressor configuration described above. It requires at least 150 GiB free on **node-local disk**, rejecting Lustre/NFS/GPFS/tmpfs, plus 30 GiB filesystem free for the final scratch SIF (also check personal quota). The 150 GiB is a conservative planning floor for extracted blobs, expanded root filesystem, temporary files and SIF; it is not a measured peak. No persistent cache is needed: build uses `--disable-cache`, with private cache/temp/XDG cache paths under `$SLURM_TMPDIR`. Temporary files disappear when the job ends.

```sh
cd /scratch/jerzim/capstone-mri
module load "$CAPSTONE_PYTHON_MODULE" apptainer
mkdir -p outputs/logs
sbatch --account=def-amirs_cpu cluster/unet-prepare.sbatch
# If the verified CPU association requires a named partition, add --partition=NAME.
```

Submission must be from the checkout root because Slurm opens the relative log path before the script starts. The job loads modules, activates `CAPSTONE_ENV`, records packages/modules and runs conversion through `srun --cpu-bind=cores`. Build and launcher checks refuse login-node execution.

The preparation job verifies original T1/model hashes, OCI identity, SIF copy and inner binary hash, then runs `ldd` and a 30-second CLI startup probe **without an image or model**. Historical `--help` alone can enter GUI mode; the safe probe uses `--action=evaluate --device=cpu` and requires the expected missing-network error. It writes the conversion receipt before publishing the SIF, then generates the pinned executable and local config after these checks. Finally it invokes the adapter's real preflight without `--run`; require `ready: true`. No model-loading or inference test occurs here.

Inspect `outputs/logs/unet-prepare-JOBID.log`, `environment-JOBID.txt`, identity/config and job status:

```sh
sacct -j JOBID --format=JobID,State,ExitCode,Elapsed,MaxRSS,ReqMem,AllocCPUS
```

If preparation fails after a SIF/config is written, inspect the log and resolve the failed preflight; do not delete verified artifacts or blindly repeat the download. Use **recover**, not build, for a valid SIF with interrupted launcher/identity/config generation:

```sh
export CAPSTONE_PREPARE_OPERATION=recover
sbatch --account=def-amirs_cpu cluster/unet-prepare.sbatch
unset CAPSTONE_PREPARE_OPERATION
```

This later command submits a compute job, with no conversion or inference. Recovery verifies the original archive, durable receipt, SIF hash and startup checks; it recreates only missing artifacts and accepts existing metadata/launcher/config only when byte-identical. A complete `.sif.partial` matching the receipt can be promoted. Invalid SIF/partial files, malformed or conflicting metadata, symlinks and orphan SIFs without a trusted receipt are refused for manual review. A fully published config whose preflight failed can be checked again without rebuilding. Preserve the archive and receipt until validation and backup are complete. Do not delete or automatically replace artifacts to make an error disappear.

## Integration and remaining inference gate

The original `unet.template.json` and `cluster/segmentation.sbatch` remain unchanged. The generated config uses the new launcher as `executable`; relative paths in a config resolve from the config's directory. The generated launcher uses `exec apptainer exec`, calls `/opt/unet-studio/unet_studio`, and forwards every runner argument unchanged, including spaces. It uses a checked local SIF, never a registry URI.

The launcher binds this checkout's `inputs/` **read-only** and `outputs/` **read/write** at identical absolute paths, with the run directory explicitly restored using `--pwd`. `--contain` and disabled site/host filesystem binds keep the source-data mount separate from writable results. The adapter creates `outputs/segmentation/run_*/input/T1_RAS.nii.gz`; upstream writes beside that staged input as `T1_RAS.nii.gz.seg.nii.gz`, exactly as the adapter expects. No source image or model is made writable by this launcher. This layout assumes real directories under the checkout, not symlinks to unrelated trees.

`--cleanenv` preserves image-defined runtime libraries while explicit `--env` passes offscreen Qt and all five runner thread variables. The launcher checks the thread count against allocated CPUs, avoids GPU passthrough, and checks the actual SIF against its embedded SHA256 for every invocation; the adapter verifies the generated launcher hash against the execution config. SIF verification reads the image and counts toward the runner's backend timeout.

The adapter now samples the sum of backend **process-group** RSS instead of the launcher PID alone. This covers ordinary container descendants without a PID namespace; shared pages may be counted repeatedly, peaks between samples and processes changing groups can still be missed. The 24 GiB sample threshold and 30-minute timeout remain; Slurm's 32 GiB job allocation/cgroup is the overall limit. The resource report now uses `sampled_peak_process_group_rss_mib`. Check actual OOM status and memory with `sacct`; sampled RSS is not a guarantee.

Only after preparation succeeds, review the generated config/identity and schedule a separate controlled inference test using the existing segmentation script, `CAPSTONE_SEGMENT_CONFIG="$CAPSTONE_ROOT/configs/segmentation/narval.local.json"`, the same loaded modules/virtualenv and a verified account. For Narval use `--time=01:00:00` on future submission (overrides the generic script's 45 minutes; backend timeout stays 30 minutes). Narval normally requires jobs >=1 hour, except short test jobs. No inference submission is part of this step. Model loading, segmentation quality, pure CSF handling and diffusion-space registration remain unvalidated/separate.
