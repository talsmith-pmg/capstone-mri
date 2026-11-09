#!/bin/bash
# Offline conversion and startup validation only. No model loading or inference.
# Resource requests are initial estimates; review sacct after this job.
#SBATCH --job-name=unet-prepare
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=02:00:00
#SBATCH --output=outputs/logs/unet-prepare-%j.log
set -euo pipefail
: "${SLURM_JOB_ID:?Submit through Slurm}"
: "${SLURMD_NODENAME:?Compute node required}"
: "${CAPSTONE_PYTHON_MODULE:?Set the verified Python module used by CAPSTONE_ENV}"
module load "$CAPSTONE_PYTHON_MODULE" apptainer
export CAPSTONE_ROOT="${CAPSTONE_ROOT:-$SLURM_SUBMIT_DIR}"
source "$CAPSTONE_ROOT/cluster/common.sh"
module list 2>&1
apptainer --version
df -h "$SLURM_TMPDIR" "$CAPSTONE_ROOT"
# build enforces 8 GiB compressor cache / <=4 processors through supported
# Apptainer 1.3.5 config directives; affinity alone does not limit cache memory.
operation="${CAPSTONE_PREPARE_OPERATION:-build}"
[[ "$operation" == build || "$operation" == recover ]] || { echo 'Use build or recover' >&2; exit 1; }
srun --cpu-bind=cores python scripts/prepare_unet_narval.py "$operation"
