#!/bin/bash
#SBATCH --job-name=mono-pilot
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=64G
#SBATCH --time=01:00:00
#SBATCH --output=runs/pilot-%j.log
set -euo pipefail
module load python/3.11.5
source venv/bin/activate
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1
python -m pip freeze > "runs/environment-${SLURM_JOB_ID}.txt"
TIMEFORMAT='Elapsed: %3R seconds; user CPU: %3U seconds; system CPU: %3S seconds'
time python -u code/pilot.py
