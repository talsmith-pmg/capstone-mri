#!/bin/bash
# Login-node package setup only. Run as a child process; never source this file.
set -euo pipefail
die() { printf '%s\n' "$*" >&2; exit 1; }
[[ "$(uname -s)" == Linux ]] || die 'Run this script on Narval, not the Mac/FSL environment.'
[[ -z "${SLURMD_NODENAME:-}" ]] || die 'Prepare the Python environment on the login node.'
: "${CAPSTONE_PYTHON_MODULE:?Select a verified exact Python module, e.g. python/3.11.5}"
: "${CAPSTONE_ENV:?Set a new dedicated directory below HOME/venvs}"
[[ "$CAPSTONE_PYTHON_MODULE" =~ ^python/[0-9]+\.[0-9]+\.[0-9]+$ ]] || die 'Use an exact python/X.Y.Z module.'
type module >/dev/null 2>&1 || die 'The Alliance module command is unavailable.'
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$root"
[[ ! -e "$CAPSTONE_ENV" && ! -L "$CAPSTONE_ENV" ]] || die 'Environment already exists; inspect it rather than replacing it.'
# Remove inherited Python/Conda activation before selecting the module runtime.
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV CONDA_PREFIX CONDA_DEFAULT_ENV
module purge
module load "$CAPSTONE_PYTHON_MODULE" apptainer
module is-loaded "$CAPSTONE_PYTHON_MODULE" || die 'Requested Python module was not loaded.'
module_python="$(command -v python)"
# -I excludes user packages and Python environment overrides. Confirm this is the
# selected Alliance module interpreter, not a previously active FSL/Conda/venv.
"$module_python" -I - "$CAPSTONE_PYTHON_MODULE" "$CAPSTONE_ENV" <<'PY'
from pathlib import Path
import sys
version = tuple(map(int, sys.argv[1].split('/')[1].split('.')))
exe = Path(sys.executable).resolve()
target = Path(sys.argv[2]).expanduser()
assert sys.version_info[:3] == version and version >= (3, 10, 0), 'Wrong Python module version'
assert sys.prefix == sys.base_prefix and exe.is_relative_to('/cvmfs'), 'Not a standalone Alliance module Python'
assert 'fsl' not in str(exe).lower(), 'FSL Python is forbidden'
assert target.is_absolute() and target.resolve().is_relative_to((Path.home() / 'venvs').resolve()), 'Use HOME/venvs for this dedicated environment'
assert 'fsl' not in str(target.resolve()).lower(), 'FSL environment is forbidden'
assert not target.exists() and not target.is_symlink(), 'Environment already exists'
PY
mkdir -p "$(dirname "$CAPSTONE_ENV")"
mkdir "$CAPSTONE_ENV"  # Exclusive ownership of this previously absent directory.
"$module_python" -I -m virtualenv --no-download --symlinks --python "$module_python" "$CAPSTONE_ENV"
env_python="$CAPSTONE_ENV/bin/python"
# Verify the environment and base interpreter BEFORE the first pip installation.
"$env_python" -I - "$CAPSTONE_ENV" "$module_python" <<'PY'
from pathlib import Path
import sys
expected = Path(sys.argv[1]).resolve()
assert Path(sys.prefix).resolve() == expected and sys.prefix != sys.base_prefix, 'Wrong virtual environment'
assert Path(sys.executable).parent.resolve() == expected / 'bin', 'Wrong environment executable'
assert Path(sys.executable).resolve() == Path(sys.argv[2]).resolve(), 'Virtualenv uses a different base interpreter'
assert 'fsl' not in str(expected).lower(), 'FSL environment is forbidden'
PY
"$env_python" -I -m pip install --no-index --upgrade pip setuptools wheel
"$env_python" -I -m pip install --no-index --no-build-isolation -e '.[segmentation]'
"$env_python" -I -m pip check
mkdir -p outputs/logs
"$env_python" -I -m pip freeze > outputs/logs/segmentation-environment.txt
module -t list 2> outputs/logs/segmentation-modules.txt
printf 'Prepared %s with %s. Activate it separately after this script succeeds.\n' "$CAPSTONE_ENV" "$CAPSTONE_PYTHON_MODULE"
