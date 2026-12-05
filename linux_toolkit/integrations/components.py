"""Import the reviewed V1 logic modules that V2 reuses. One implementation, two front ends, until V1 is retired."""
from __future__ import annotations

import importlib
import sys

from ..core import paths
from ..core.errors import ToolkitError


def load(module: str, *folders: str):
    found = [paths.component_dir(f) for f in folders]
    if not all(found):
        raise ToolkitError("component_missing", name=folders[0])
    for folder in found:
        if str(folder) not in sys.path:
            sys.path.append(str(folder))
    return importlib.import_module(module)
