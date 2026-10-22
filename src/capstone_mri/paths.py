"""Project paths shared by the preserved workflows."""
import os
from pathlib import Path

SUBJECT = "Mono20221220_Dec_78dir"


def project_root():
    if os.environ.get("CAPSTONE_ROOT"):
        return Path(os.environ["CAPSTONE_ROOT"]).expanduser().resolve()
    for start in [Path(__file__).resolve().parent, Path.cwd().resolve()]:
        for p in [start, *start.parents]:
            if (p / "configs/project.json").is_file():
                return p
    raise RuntimeError("Set CAPSTONE_ROOT to the checkout containing configs/project.json")


def inputs_dir():
    return Path(os.environ.get("CAPSTONE_INPUTS", project_root() / "inputs")).expanduser().resolve()


def outputs_dir():
    return Path(os.environ.get("CAPSTONE_OUTPUTS", project_root() / "outputs")).expanduser().resolve()


def mono_data():
    return Path(os.environ.get("MONO_DATA", inputs_dir() / SUBJECT)).expanduser().resolve()


def prepare_directories():
    for p in [inputs_dir(), inputs_dir() / "raw", inputs_dir() / "models/unet_studio", outputs_dir(), outputs_dir() / "logs"]:
        p.mkdir(parents=True, exist_ok=True)
