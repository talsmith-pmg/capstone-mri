#!/bin/bash
# WARNING: includes the original heavy tracking and connectivity calculation.
# Default stride 100 is a pilot. Set MONO_SEED_STRIDE=1 only after a measured pilot.
#SBATCH --job-name=capstone-tracking
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=64G
#SBATCH --time=03:00:00
#SBATCH --output=outputs/logs/tractography-run-%j.log
set -euo pipefail
export CAPSTONE_ROOT="${CAPSTONE_ROOT:-$SLURM_SUBMIT_DIR}"
source "$CAPSTONE_ROOT/cluster/common.sh"
python scripts/capstone tractography run --seed-stride "${MONO_SEED_STRIDE:-100}" --execute
