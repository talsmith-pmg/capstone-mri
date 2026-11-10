"""Lightweight CLI. Planning/help never imports MRI packages or launches analysis."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from . import __version__
from .paths import project_root, inputs_dir, outputs_dir, mono_data, prepare_directories
from .runtime import WARNING, require_compute_job


def make_parser():
    p = argparse.ArgumentParser(prog="capstone-mri", description="Macaque MRI workflow framework. Existing workflows default to plan-only; new operations are placeholders.", epilog=WARNING)
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--project-root", type=Path, help="Checkout root; otherwise CAPSTONE_ROOT or source checkout")
    sub = p.add_subparsers(dest="group", required=True)
    sub.add_parser("init-dirs", help="Create ignored input/output directories in a fresh clone")
    sub.add_parser("paths", help="Print resolved input/output and baseline locations")
    inspect = sub.add_parser("inspect", help="Existing bounded inspection tools (default: plan only)")
    ins = inspect.add_subparsers(dest="operation", required=True)
    for name, help_ in [("results", "Existing image/track preview"), ("masks", "Existing image/mask audit"), ("qc", "Existing mask QC images"), ("report", "Regenerate historical provenance report")]:
        s = ins.add_parser(name, help=help_)
        s.add_argument("--input-dir", type=Path)
        s.add_argument("--output-dir", type=Path)
        s.add_argument("--execute", action="store_true", help="Run the inspection; otherwise print the plan")
    tract = sub.add_parser("tractography", help="Preserved heavy tracking; planned selection operations", epilog=WARNING)
    tr = tract.add_subparsers(dest="operation", required=True)
    for name in ["pilot", "run"]:
        s = tr.add_parser(name, help="Existing sampled-seed pilot" if name == "pilot" else "Existing clean notebook tracking/connectivity workflow", epilog=WARNING)
        s.add_argument("--input-dir", type=Path)
        s.add_argument("--output-dir", type=Path)
        s.add_argument("--seed-stride", type=int, default=100, help="Notebook run only: 100 is a subsampled pilot; 1 uses full seed density")
        s.add_argument("--execute", action="store_true", help="Run only inside an allocated Slurm compute job")
    s = tr.add_parser("select", help="PLANNED: endpoint/through-region and mask selection")
    s.add_argument("--tractogram", type=Path, required=True)
    s.add_argument("--reference", type=Path, required=True)
    s.add_argument("--atlas", type=Path)
    s.add_argument("--region-a", type=int)
    s.add_argument("--region-b", type=int)
    s.add_argument("--include-mask", type=Path, action="append", default=[])
    s.add_argument("--exclude-mask", type=Path, action="append", default=[])
    s.add_argument("--mode", choices=["endpoints", "through"], default="endpoints")
    s.add_argument("--output", type=Path, required=True)
    s = tr.add_parser("bundle", help="PLANNED: named anatomical bundle selection")
    s.add_argument("--definition", type=Path, required=True)
    s.add_argument("--tractogram", type=Path, required=True)
    s.add_argument("--output", type=Path, required=True)
    segment = sub.add_parser("segment", help="Existing experimental segmentation adapter", epilog=WARNING)
    seg = segment.add_subparsers(dest="operation", required=True)
    s = seg.add_parser("unet", help="Plan/run existing UNet-Studio adapter; no pure CSF output", epilog=WARNING)
    s.add_argument("--config", type=Path, help="Adapter JSON; relative paths resolve from the JSON directory")
    s.add_argument("--image", type=Path, help="Override structural MRI input")
    s.add_argument("--output-dir", type=Path)
    s.add_argument("--modality", choices=["T1", "T2"], default="T1", help="Existing adapter supports only its pinned T1 model; T2 is reserved")
    s.add_argument("--execute", action="store_true", help="Run only inside an allocated Slurm compute job")
    pre = sub.add_parser("preprocess", help="Acquisition plan; execution is NOT implemented", epilog=WARNING)
    pp = pre.add_subparsers(dest="operation", required=True)
    for name in ["plan", "run"]:
        s = pp.add_parser(name, help="Show required steps" if name == "plan" else "PLANNED; refuses to execute unreviewed supplied examples")
        s.add_argument("--config", type=Path)
    pipeline = sub.add_parser("pipeline", help="Subject-independent experimental segmentation, edges, registration and tracking", epilog=WARNING)
    stages = pipeline.add_subparsers(dest="operation", required=True)
    for name in ["prepare", "run", "track"]:
        s = stages.add_parser(name, help={"prepare":"Generate refined labels and registration QC", "run":"Run all stages under configured review policy", "track":"Track from an unchanged prepared run"}[name])
        s.add_argument("--config", type=Path, required=True)
        s.add_argument("--execute", action="store_true", help="Compute allocation required; default prints plan only")
        if name == "track":
            s.add_argument("--run", type=Path, required=True)
            s.add_argument("--review", type=Path, help="Completed review JSON matching this run")
        else:
            choice = s.add_mutually_exclusive_group()
            choice.add_argument("--subject", help="Subject ID; default processes all sequentially")
            choice.add_argument("--index", type=int, help="Zero-based manifest subject index for Slurm arrays")
    return p


def main(argv=None):
    args = make_parser().parse_args(argv)
    if args.project_root:
        os.environ["CAPSTONE_ROOT"] = str(args.project_root.expanduser().resolve())
    try:
        root = project_root()
        if args.group == "pipeline":
            from .pipeline.command import command
            return command(args)
        if args.group == "init-dirs":
            prepare_directories()
            print("Created input/output directories; their entire contents are ignored by Git.")
            return 0
        if args.group == "paths":
            print(json.dumps({"project_root": str(root), "inputs": str(inputs_dir()), "outputs": str(outputs_dir()), "mono": str(mono_data())}, indent=2))
            return 0
        if args.group == "tractography" and args.operation in ["select", "bundle"]:
            print("Not implemented: CLI contract and module placeholders only. See docs/CLI.md.", file=sys.stderr)
            return 2
        if args.group == "preprocess":
            config = args.config or root / "configs/preprocessing/template.json"
            if args.operation == "run":
                print("Not implemented: do not run the supplied preprocessing examples unchanged. See docs/PREPROCESSING.md.", file=sys.stderr)
                return 2
            print(json.dumps({"status": "planning only", "config": str(config), "warning": WARNING, "steps": ["Validate DWI gradients, phase encoding and readout metadata", "Review acquisition-specific conversion/brain masking/TOPUP/EDDY", "Prepare structural image and tissue classification", "Register tissue maps into final DWI space", "Inspect QC before tracking"], "supplied_examples": str(root / "legacy/supplied/preprocessing_scripts")}, indent=2))
            return 0
        env = os.environ.copy()
        env["CAPSTONE_ROOT"] = str(root)
        env["PYTHONPATH"] = str(root / "src") + os.pathsep + env.get("PYTHONPATH", "")
        data = getattr(args, "input_dir", None) or mono_data()
        env["MONO_DATA"] = str(Path(data).expanduser().resolve())
        if args.group == "inspect":
            modules = {"results": "capstone_mri.inspection", "masks": "capstone_mri.provenance.inspect_masks", "qc": "capstone_mri.provenance.qc", "report": "capstone_mri.provenance.report"}
            output = args.output_dir or outputs_dir() / ("learning" if args.operation == "results" else "provenance")
            env["CAPSTONE_INSPECTION_OUTPUT"] = str(Path(output).expanduser().resolve())
            command = [sys.executable, "-m", modules[args.operation]]
        elif args.group == "segment":
            if args.modality == "T2":
                print("Not implemented: no pinned, tested T2 adapter/model. Do not apply the T1 model to T2 data.", file=sys.stderr)
                return 2
            config = args.config or root / "configs/segmentation/mono.local.json"
            if not config.exists():
                config = root / "configs/segmentation/unet.template.json"
            command = [sys.executable, "-m", "capstone_mri.segmentation.unet_studio", "--config", str(config.resolve())]
            if args.image:
                command += ["--t1", str(args.image.expanduser().resolve())]
            if args.output_dir:
                command += ["--output-root", str(args.output_dir.expanduser().resolve())]
            if args.execute:
                command.append("--run")
        else:
            output = args.output_dir or outputs_dir() / "tractography"
            env["MONO_OUTPUT"] = str(Path(output).expanduser().resolve())
            if args.operation == "pilot":
                command = [sys.executable, "-m", "capstone_mri.tractography.pilot"]
            else:
                if args.seed_stride < 1:
                    raise ValueError("seed-stride must be at least 1")
                env["MONO_SEED_STRIDE"] = str(args.seed_stride)
                env["MONO_RUN_HEAVY"] = "1"
                command = [sys.executable, "-m", "capstone_mri.tractography.notebook_run"]
        heavy = args.group in ["segment", "tractography"]
        plan = {"mode": "execute" if args.execute else "plan only", "command": command, "input_dir": env["MONO_DATA"], "output_dir": env.get("CAPSTONE_INSPECTION_OUTPUT", env.get("MONO_OUTPUT", str(args.output_dir or outputs_dir() / "segmentation") if args.group == "segment" else None)), "status": "preserved experimental workflow; not scientifically revalidated by repository setup"}
        if heavy:
            plan["warning"] = WARNING
        print(json.dumps(plan, indent=2), flush=True)
        if not args.execute:
            return 0
        if heavy:
            require_compute_job()
        return subprocess.call(command, env=env, cwd=root)
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
