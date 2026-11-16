#!/bin/bash
# Experimental refinement of EXISTING native-T2 labels, not UNet inference.
# Resource requests are estimates; compare all results to the supplied baseline.
#SBATCH --job-name=capstone-t2-refine
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=16G
#SBATCH --time=00:30:00
#SBATCH --output=outputs/logs/t2-refine-%j.log
set -euo pipefail
export CAPSTONE_ROOT="${CAPSTONE_ROOT:-$SLURM_SUBMIT_DIR}"
source "$CAPSTONE_ROOT/cluster/common.sh"
: "${CAPSTONE_T2:?Set the native T2 image path}"
: "${CAPSTONE_T2_LABELS:?Set the existing native T2 tissue labels path}"
python -m capstone_mri.segmentation.edge_refine \
  --t2 "$CAPSTONE_T2" --labels "$CAPSTONE_T2_LABELS" \
  --output "${CAPSTONE_OUTPUTS:-$CAPSTONE_ROOT/outputs}/segmentation/t2_refine_${SLURM_JOB_ID}" \
  --edge-sigma-mm "${CAPSTONE_EDGE_SIGMA_MM:-0.5}" \
  --smoothness-weight "${CAPSTONE_SMOOTHNESS_WEIGHT:-0.25}" \
  --wm-sensitivity "${CAPSTONE_WM_SENSITIVITY:-0.5}" --execute
