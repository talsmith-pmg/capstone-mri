#!/bin/bash
# WARNING: experimental heavy inference. Configure a compatible Linux binary.
# Memory/time requests are starting estimates, not measured guarantees.
#SBATCH --job-name=capstone-segment
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=32G
#SBATCH --time=00:45:00
#SBATCH --output=outputs/logs/segmentation-%j.log
set -euo pipefail
export CAPSTONE_ROOT="${CAPSTONE_ROOT:-$SLURM_SUBMIT_DIR}"
source "$CAPSTONE_ROOT/cluster/common.sh"
: "${CAPSTONE_SEGMENT_CONFIG:?Set a reviewed Linux segmentation JSON config}"
python scripts/capstone segment unet --config "$CAPSTONE_SEGMENT_CONFIG" --execute
