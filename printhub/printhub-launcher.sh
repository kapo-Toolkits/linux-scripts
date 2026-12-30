#!/bin/sh
# PrintHub launcher.
#   installed:  <prefix>/bin/printhub  ->  <prefix>/lib/printhub/{printhub/, venv/ (PySide6, if the system has none)}
#   from a checkout of linux-scripts:  printhub/printhub-launcher.sh  runs the package next to it
here="$(dirname "$(readlink -f "$0")")"
if [ -d "$here/../lib/printhub/printhub" ]; then app="$here/../lib/printhub"; else app="$here"; fi
py=python3
[ -x "$app/venv/bin/python" ] && py="$app/venv/bin/python"
# without PySide6 the program itself says which command installs it on this system
PYTHONPATH="$app${PYTHONPATH:+:$PYTHONPATH}" exec "$py" -m printhub "$@"
