#!/bin/sh
# Linux Toolkit 2.0, installed by linux-scripts (kapo-Toolkits):
#   <prefix>/bin/linux-toolkit  ->  <prefix>/lib/linux-toolkit/{app/ (the toolkit), venv/ (PySide6, if the system has none)}
here="$(dirname "$(readlink -f "$0")")"
exec python3 "$here/../lib/linux-toolkit/app/scripts/run-v2.py" "$@"
