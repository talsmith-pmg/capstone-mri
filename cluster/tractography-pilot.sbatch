#!/bin/bash
# WARNING: heavy computation. Submit on Compute Canada / Alliance.
# Supply --account=<YOUR_VERIFIED_ACCOUNT> to sbatch. Review resources first.
#SBATCH --job-name=capstone-pilot
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=64G
#SBATCH --time=01:00:00
#SBATCH --output=outputs/logs/tractography-pilot-%j.log
set -euo pipefail
export CAPSTONE_ROOT="${CAPSTONE_ROOT:-$SLURM_SUBMIT_DIR}"
source "$CAPSTONE_ROOT/cluster/common.sh"
python scripts/capstone tractography pilot --execute
