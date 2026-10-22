#!/bin/bash
# PLACEHOLDER ONLY. The acquisition-specific preprocessing recipe is missing.
# Do not submit the supplied legacy examples unchanged.
#SBATCH --job-name=capstone-preprocessing-plan
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --mem=1G
#SBATCH --time=00:05:00
#SBATCH --output=outputs/logs/preprocessing-plan-%j.log
set -euo pipefail
export CAPSTONE_ROOT="${CAPSTONE_ROOT:-$SLURM_SUBMIT_DIR}"
source "$CAPSTONE_ROOT/cluster/common.sh"
python scripts/capstone preprocess plan
