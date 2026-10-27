# Mono T1 UNet-Studio setup and decision log

**Updated:** 2026-10-27

**Status:** Inputs staged and model checksum verified on Narval; container preparation and inference pending. No new segmentation has been produced in this setup sequence.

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
| `inputs/Mono20221220_Dec_78dir/Mono20221220_gslider_78dir_t1.nii.gz` | ~27 MB | Present; transfer checksum comparison still pending |
| `inputs/models/unet_studio/rhesus.t1w.seg5.net.gz` | ~5.3 MB | SHA256 below matched both the local download and Narval copy |

```text
63cb5871b34c5e0e21f7991ad4abce7be8245ad0cfcc3eea1da1ed0007b6bd86
```

The model was downloaded locally from historical upstream revision `311a542b4009cff17f053d49e3091559f3764ca2`, matching the adapter's model pin. Reproduce from the local repository root:

```sh
mkdir -p inputs/models/unet_studio
curl -fL --retry 3 \
  -o inputs/models/unet_studio/rhesus.t1w.seg5.net.gz \
  'https://raw.githubusercontent.com/frankyeh/UNet-Studio-Data/311a542b4009cff17f053d49e3091559f3764ca2/network/rhesus.t1w.seg5.net.gz'
shasum -a 256 inputs/models/unet_studio/rhesus.t1w.seg5.net.gz
```

For a fresh setup, create the Narval directories above, then copy the original T1 and verified model into those exact destinations using the usual authenticated file-transfer connection. The actual transfer command was not recorded. Re-run `ls` and `sha256sum` on Narval; compare the T1 hash with local `shasum -a 256` as well. Git does not transfer these ignored files.

## 3. Proposed runtime — not downloaded or tested on Narval

Work mode's historical package inspection recommended official `dsistudio/unetstudio:sun-2025-09-05` via Apptainer, pinned to this Linux/AMD64 image digest:

```text
docker://docker.io/dsistudio/unetstudio@sha256:f356f3848ffb51d7ccaac6eb65d7df87bbbcdd3c0559595b29fe9f06f368e5f6
```

Its reported source revision `0e2c0a7` matches the adapter's `packaged-2025-09` contract: `--image`, `--network`, `--device=cpu`, `--output_format=0` and output `T1_RAS.nii.gz.seg.nii.gz` beside the staged input. The inspected February 2026 image used `--source` and `.result.nii.gz`, so substituting it would break the unchanged adapter.

The historical bare Linux ZIP needs external Qt, LibTorch and CUDA-linked runtime libraries even when selecting CPU computation. The container supplies that runtime environment and avoids manually reconstructing those dependencies. This is an installation candidate; library loading, model loading and inference on Narval remain unvalidated. The model is supplied separately.

Proposed preparation commands only; first confirm a permitted image-preparation location and sufficient conversion space. Work mode estimated ~11.57 GiB compressed, plus cache/temp/SIF space:

```sh
module load apptainer
mkdir -p "$SCRATCH/capstone-mri/tools" \
  "$SCRATCH/capstone-mri/apptainer-cache" \
  "$SCRATCH/capstone-mri/apptainer-tmp"
export APPTAINER_CACHEDIR="$SCRATCH/capstone-mri/apptainer-cache"
export APPTAINER_TMPDIR="$SCRATCH/capstone-mri/apptainer-tmp"
apptainer pull "$SCRATCH/capstone-mri/tools/unet-studio-2025-09-05.sif" \
  docker://docker.io/dsistudio/unetstudio@sha256:f356f3848ffb51d7ccaac6eb65d7df87bbbcdd3c0559595b29fe9f06f368e5f6
```

The registry digest is not a SIF checksum. After conversion, record the SIF SHA256 and verify the inner `/opt/unet-studio/unet_studio` executable against Work mode's reported SHA256 `edc349aaab22402905090b5ccb5a5f173e296edc4bc40bda15b68c1bcd14a2a7`.

## 4. Pending steps

1. Compare local/Narval T1 checksums. Confirm the code checkout, its revision, available Python module and Slurm account on Narval; these are not established by the input-directory listings.
2. Prepare the pinned SIF, record its identity, then check libraries and CLI inside an allocated compute job.
3. Create a dedicated Python environment using the repository's `segmentation` extra (NumPy, nibabel, matplotlib). Host PyTorch and DIPY are unnecessary for this route.
4. Add an external launcher and `configs/segmentation/narval.local.json` with actual scratch paths. The launcher must preserve arguments, file paths and working directory, bind inputs/outputs, and pass threading settings plus `QT_QPA_PLATFORM=offscreen` through `--cleanenv`; CPU execution needs no `--nv`. The config's `executable_sha256` must hash the launcher; record SIF and inner-binary hashes separately. Relative config paths resolve from the JSON directory.
5. Run the adapter's real preflight from the Narval checkout in the dedicated environment:

   ```sh
   PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}" \
     python -m capstone_mri.segmentation.unet_studio \
     --config configs/segmentation/narval.local.json
   ```

   Require `ready: true`. This checks inputs/configuration, not backend execution; the top-level `scripts/capstone segment unet` plan alone does not validate readiness.
6. Perform a controlled compute-node model-loading/inference test. Current starting estimates are 1 CPU, 32 GiB/45 minutes in Slurm, with a 24 GiB sampled backend RSS threshold and 30-minute backend timeout. Container child memory may escape the adapter's sampling; Slurm remains the allocation boundary. Create `outputs/logs/` before submission and record environment, logs, runtime and memory.
7. Review labels and geometry before claiming success. Outputs remain in original structural T1 space; diffusion-space comparison requires reviewed registration/resampling. The historical model is experimental: class 5 is **Others, not pure CSF**.

Append dated outcomes and exact commands here as each pending step is completed.
