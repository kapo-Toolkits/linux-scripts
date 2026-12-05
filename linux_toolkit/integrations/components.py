"""Import the reviewed V1 logic modules that V2 reuses. One implementation, two front ends, until V1 is retired."""
from __future__ import annotations

import importlib
import importlib.util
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


def load_script(path: str):
    """A V1 program whose file name is not a module name (autostart-gui.py): import it for its logic only.
    The file must have no side effects on import (no window, no questions)."""
    file = paths.REPO_ROOT / path
    if not file.is_file():
        raise ToolkitError("component_missing", name=path)
    name = "linux_toolkit_v1_" + file.stem.replace("-", "_")
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, file)
        if spec is None or spec.loader is None:
            raise ToolkitError("component_missing", name=path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sys.modules[name] = module
    return sys.modules[name]
