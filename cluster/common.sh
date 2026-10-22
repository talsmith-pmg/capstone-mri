#!/bin/bash
# Source from a Slurm script, submitted from the repository root.
set -euo pipefail
: "${SLURM_JOB_ID:?Run through sbatch on Compute Canada / Alliance}"
: "${SLURMD_NODENAME:?A compute-node allocation is required}"
: "${CAPSTONE_ENV:?Set CAPSTONE_ENV to a dedicated analysis virtualenv; see docs/SETUP.md}"
export CAPSTONE_ROOT="${CAPSTONE_ROOT:-$SLURM_SUBMIT_DIR}"
test -f "$CAPSTONE_ROOT/configs/project.json"
source "$CAPSTONE_ENV/bin/activate"
cd "$CAPSTONE_ROOT"
export PYTHONPATH="$CAPSTONE_ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
mkdir -p "${CAPSTONE_OUTPUTS:-$CAPSTONE_ROOT/outputs}/logs"
python -m pip freeze > "${CAPSTONE_OUTPUTS:-$CAPSTONE_ROOT/outputs}/logs/environment-${SLURM_JOB_ID}.txt"
