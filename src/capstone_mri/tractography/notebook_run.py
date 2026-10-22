"""Execute the existing cleaned notebook's code cells on a compute node.

This is a launch adapter, not a new tractography implementation. The notebook
keeps its original tracking/connectivity logic and its own execution guard.
"""
import json
import os
from capstone_mri.paths import project_root
from capstone_mri.runtime import require_compute_job


def main():
    require_compute_job()
    if os.environ.get("MONO_RUN_HEAVY") != "1":
        raise RuntimeError("Set MONO_RUN_HEAVY=1 explicitly inside the compute job")
    path = project_root() / "notebooks/Mono_tractography_clean.ipynb"
    notebook = json.loads(path.read_text())
    namespace = {"__name__": "__main__", "__file__": str(path)}
    for index, cell in enumerate(notebook["cells"], 1):
        if cell["cell_type"] == "code":
            print(f"Executing preserved notebook cell {index}", flush=True)
            exec(compile("".join(cell["source"]), f"{path}:cell-{index}", "exec"), namespace)


if __name__ == "__main__":
    main()
