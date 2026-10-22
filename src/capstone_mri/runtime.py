"""Compute Canada execution boundary; never launches or submits a job."""
import os
import platform

WARNING = "HEAVY COMPUTATION: run segmentation and tractography on a Compute Canada / Alliance compute node, never on this Mac or a login node."


def require_compute_job():
    if platform.system() != "Linux" or not os.environ.get("SLURM_JOB_ID") or not os.environ.get("SLURMD_NODENAME"):
        raise RuntimeError(WARNING + " An allocated Slurm compute-node job is required.")
