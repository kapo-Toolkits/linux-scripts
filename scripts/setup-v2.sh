#!/bin/sh
# Prepare Linux Toolkit 2.0 in this checkout: a private Python environment in .venv with PySide6 (about 250 MB download).
# Nothing is installed system-wide and no administrator rights are used.   sh scripts/setup-v2.sh
set -eu
root="$(dirname "$(dirname "$(readlink -f "$0")")")"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "Linux Toolkit 2.0 needs Python 3.10 or newer."; exit 1; }
python3 -m venv "$root/.venv" || { echo "Python's venv module is missing (Debian / Ubuntu: sudo apt install python3-venv)."; exit 1; }
"$root/.venv/bin/python" -m pip install --quiet "PySide6-Essentials>=6.6,<7" "jsonschema>=4.10"
echo "Ready. Start it with:  $root/scripts/linux-toolkit"
