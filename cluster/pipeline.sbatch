#!/bin/bash
# Experimental MRI workflow. Load reviewed AFNI/ANTs/Python modules before sbatch.
# Account is supplied by the caller; resource requests are starting estimates.
#SBATCH --job-name=capstone-pipeline
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=64G
#SBATCH --time=04:00:00
#SBATCH --output=outputs/logs/pipeline-%A_%a.log
set -euo pipefail
export CAPSTONE_ROOT="${CAPSTONE_ROOT:-$SLURM_SUBMIT_DIR}"
source "$CAPSTONE_ROOT/cluster/common.sh"
: "${CAPSTONE_PIPELINE_CONFIG:?Set CAPSTONE_PIPELINE_CONFIG to a reviewed subject manifest}"
mode="${CAPSTONE_PIPELINE_OPERATION:-run}"
case "$mode" in
  prepare|run)
    args=()
    if [[ -n "${SLURM_ARRAY_TASK_ID:-}" ]]; then args+=(--index "$SLURM_ARRAY_TASK_ID"); fi
    if [[ -n "${CAPSTONE_PIPELINE_SUBJECT:-}" ]]; then
      [[ -z "${SLURM_ARRAY_TASK_ID:-}" ]] || { echo 'Do not combine subject selection and a job array'; exit 2; }
      args+=(--subject "$CAPSTONE_PIPELINE_SUBJECT")
    fi
    python scripts/capstone pipeline "$mode" --config "$CAPSTONE_PIPELINE_CONFIG" "${args[@]}" --execute
    ;;
  track)
    : "${CAPSTONE_PIPELINE_RUN:?Set the prepared run directory}"
    args=()
    if [[ -n "${CAPSTONE_PIPELINE_REVIEW:-}" ]]; then args+=(--review "$CAPSTONE_PIPELINE_REVIEW"); fi
    python scripts/capstone pipeline track --config "$CAPSTONE_PIPELINE_CONFIG" --run "$CAPSTONE_PIPELINE_RUN" "${args[@]}" --execute
    ;;
  *) echo 'CAPSTONE_PIPELINE_OPERATION must be prepare, run or track'; exit 2 ;;
esac
