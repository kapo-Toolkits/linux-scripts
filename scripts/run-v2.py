#!/usr/bin/env python3
"""Start Linux Toolkit 2.0 from the folder around this file (a checkout, or the copy install.sh made), with its private
Python environment when there is one: <folder>/../venv (installed) or <folder>/.venv (scripts/setup-v2.sh)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def private_python(root=ROOT):
    for venv in (os.path.join(os.path.dirname(root), "venv"), os.path.join(root, ".venv")):
        python = os.path.join(venv, "bin", "python")
        if os.access(python, os.X_OK):
            return venv, python
    return None


found = private_python()
if found and os.path.realpath(sys.prefix) != os.path.realpath(found[0]):
    os.execv(found[1], [found[1], os.path.realpath(__file__), *sys.argv[1:]])
sys.path[0] = ROOT                          # never the folder the command happens to be run from
try:
    import jsonschema  # noqa: F401
    import PySide6  # noqa: F401
except ImportError as error:
    sys.exit(f"Linux Toolkit 2.0 needs {error.name}. Install it with:  ./install.sh linux-toolkit   (or: sh scripts/setup-v2.sh)")
from linux_toolkit.app.main import main  # noqa: E402

sys.exit(main(["linux-toolkit", *sys.argv[1:]]))
