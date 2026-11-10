# Setup README

This guide sets up the repository framework. Local inspection, cluster computation and optional GUI viewing use different environments.

## 1 Set the project directory

```sh
cd "/Users/talsmith/Desktop/School Documents/Capstone"
python3 scripts/capstone --help
python3 scripts/capstone paths
```

The CLI needs Python 3.10+. Help and plan commands use only the standard library. `scripts/capstone` also works before installing the package. After installation, the equivalent command is `capstone-mri`.

A fresh clone contains no data or installed applications. Create the ignored directories:

```sh
python3 scripts/capstone init-dirs
```

The local checkout already contains the moved data. All contents of `inputs/` and `outputs/` are ignored, including future files; the folders themselves are recreated by `init-dirs`, not represented by tracked `.gitkeep` files.

## 2 Create a dedicated local environment

Only do this when you want to execute local inspection. Do not install into the existing FSL environment. This setup change did not create an environment or install any packages.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[inspection,notebooks]'
python scripts/capstone inspect results
```

The last command prints a plan. Adding `--execute` runs the existing bounded inspection and writes to `outputs/learning/`. Inspection and QC may still use several hundred MiB and inspect many files; they are not necessary to validate the repository layout. No model inference is part of these commands.

The existing FSL Python can read MRI files if it already has the dependencies, but treat it as a read-only runtime; never run `pip install` through it. Viewer launchers in `scripts/` use the existing FSL installation. They are optional and are not opened automatically.

## 3 Review data and configuration

- Baseline bundle: `inputs/Mono20221220_Dec_78dir/`.
- Raw data for future subjects: `inputs/raw/SUBJECT_SESSION/`.
- Historical rhesus model: `inputs/models/unet_studio/rhesus.t1w.seg5.net.gz`.
- Existing Mac UNet-Studio app: `tools/unet_studio.app/`, ignored.
- Existing DSI Studio app and its installer remain at the repository root, ignored.
- Segmentation template: `configs/segmentation/unet.template.json`.
- Local Mac configuration: `configs/segmentation/mono.local.json`, ignored.

Copy the segmentation template to another `*.local.json` filename and fill in the compatible Linux executable path and SHA256 before a cluster test. Relative segmentation paths resolve from the configuration file's directory. CLI override paths resolve from your current working directory. The tracked `configs/tractography/mono.json` is a reference to the existing internal settings, not an actively consumed parameter engine.

For another checkout/data location, set `CAPSTONE_ROOT`, `CAPSTONE_INPUTS`, `CAPSTONE_OUTPUTS` and/or `MONO_DATA`. `MONO_DATA` is the complete subject-bundle directory. `--project-root` can override the checkout for a CLI invocation. The existing tracking code still expects the Mono filenames; it is not yet a general new-subject tracking algorithm.

## 4 Prepare a Compute Canada or Alliance environment

**Run segmentation and tractography only in an allocated compute job.** The CLI and preserved entry points reject local execution and login-node execution without a Slurm compute-node environment. Do not invent Slurm environment variables to bypass these checks.

Sign in to your authorized cluster account manually and complete MFA. Choose the cluster's available Python module and a valid Slurm account; these are not assumed from the old examples. Consult the [Alliance software documentation](https://docs.alliancecan.ca/wiki/Available_software) for your cluster.

Create a dedicated cluster environment, after loading the appropriate Python module:

```sh
# On the cluster, using its supported Python/module setup:
python -m venv /YOUR/CLUSTER/PATH/capstone-env
source /YOUR/CLUSTER/PATH/capstone-env/bin/activate
python -m pip install -e '.[tracking,segmentation]'
export CAPSTONE_ENV=/YOUR/CLUSTER/PATH/capstone-env
```

Follow your cluster's policies for dependency installation and its package wheelhouse. The optional dependency groups describe requirements, not a complete validated lockfile. The previous pilot recorded DIPY 1.10.0; that version is retained for the tracking dependency. Record the actual environment with every job.

Transfer this code checkout and the required inputs separately. Git does not transfer data, weights or executable packages. Do not transfer the Mac app as a Linux executable. Verify cluster storage/quota and software compatibility before submitting a job.

## 5 Launch a tracking pilot

From the repository root on the cluster:

```sh
python scripts/capstone init-dirs
python scripts/capstone tractography pilot
# Replace ACCOUNT with a verified account; this command SUBMITS a heavy job:
sbatch --account=ACCOUNT cluster/tractography-pilot.sbatch
```

Set `CAPSTONE_ENV` before submitting. Create `outputs/logs/` before submission because Slurm opens its log before the script body runs. The launch script uses `CAPSTONE_ROOT`, defaulting to `SLURM_SUBMIT_DIR`; submit from the checkout root or export the root explicitly.

The pilot requests 64 GiB and one hour, preserving the earlier job's planning choice. Resource requests are estimates requiring measurement. Sampling seeds does not make fODF loading lightweight: the selected float64 fODF alone occupies about 10.44 GiB. CPU tracking does not require a GPU.

For the cleaned notebook workflow, submit `cluster/tractography-run.sbatch`. Its default seed stride is 100. Set `MONO_SEED_STRIDE=1` only after a measured pilot and resource review for full seed density. It also executes the notebook's existing connectivity calculations.

## 6 Prepare experimental segmentation

The adapter calls the packaged September 2025 UNet-Studio CLI using `--image`, `--network` and `--output_format=0`. Current upstream source uses different options. Do not substitute an arbitrary new binary without updating and testing its interface.

The Mac package did not contain the advertised rhesus weights. The historical official T1 model was recovered from [this upstream revision](https://github.com/frankyeh/UNet-Studio-Data/tree/311a542b4009cff17f053d49e3091559f3764ca2). Its SHA256 is:

```text
63cb5871b34c5e0e21f7991ad4abce7be8245ad0cfcc3eea1da1ed0007b6bd86
```

It was removed from the current data repository in January 2025. Keep it labelled experimental; its earlier availability is not evidence of validated performance on Mono. The [official UNet-Studio documentation](https://unet-studio.labsolver.org/) lists tissue classes and platform packages. A compatible Linux package, dynamic libraries and model loading still need verification on an allocated compute node. No download/bootstrap/automatic installation is implemented in this framework.

After configuring an appropriate Linux executable and dependencies:

```sh
export CAPSTONE_SEGMENT_CONFIG="$PWD/configs/segmentation/rorqual.local.json"
python scripts/capstone segment unet --config "$CAPSTONE_SEGMENT_CONFIG"
# This submits experimental heavy inference; review account/resources first:
sbatch --account=ACCOUNT cluster/segmentation.sbatch
```

The template requests 32 GiB and limits sampled backend RSS to 24 GiB, but neither is a measured requirement. The monitor is not a hard kernel memory limit. Slurm provides the job allocation boundary. CPU is selected by the current adapter.

The initial Mac inference attempt was interrupted by a reported computer crash; its logs did not establish the cause and no segmentation was recovered. Local inference remains blocked. See [the recovery record](segmentation/RECOVERY.txt).

Outputs include native structural-space labels, WM, separate GM components, a combined GM mask, others, a tissue union, logs, geometry checks and a QC image. **No pure CSF mask is produced.** These are not diffusion-space replacements without the explicit registration/QC stage described in [PIPELINE.md](PIPELINE.md). A T2 backend/model is not yet integrated; `--modality T2` deliberately refuses execution.

## 7 Subject-independent experimental pipeline

See [PIPELINE.md](PIPELINE.md) for the complete subject manifest and cluster
launch procedure. Use a dedicated environment with `.[pipeline]` plus compatible
external AFNI/ANTs modules and, for inference, the pinned Linux segmentation
backend. The combined orchestrator supports provided corrected labels as well as
the experimental inference adapter. Incoming fODFs require explicit ordered
vertices and final diffusion references. T2 remains companion data only.

## 8 Validate the framework without analysis

```sh
python3 -m unittest discover -s tests -v
python3 scripts/capstone --help
python3 scripts/capstone preprocess plan
```

Tests cover CLI contracts, directory initialization, import behavior and compute guards. They do not validate MRI results or infer model accuracy. Nothing in setup automatically connects to Rorqual, submits jobs, opens GUI apps, fits a model or generates tractography.
