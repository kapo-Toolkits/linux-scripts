"""The toolkit's other tools. They are still their own (Tk) programs; V2 finds and starts them."""
from __future__ import annotations

import shutil
import sys
from dataclasses import dataclass
from typing import Callable, Optional

from ..core import paths, runner
from ..core.errors import ToolkitError


@dataclass(frozen=True)
class Tool:
    id: str
    command: str                # what ./install.sh installs
    script: str                 # in a checkout


TOOLS = (
    Tool("usb-eject", "usb-eject-gui", "usb-eject/usb-eject-gui.py"),
    Tool("wifi-hotspot", "hotspot-gui", "wifi-hotspot/hotspot-gui.py"),
    Tool("printer-setup", "printer-setup", "printer-setup/printer-setup-gui.py"),
    Tool("autostart", "autostart-manager", "autostart/autostart-gui.py"),
    Tool("devops-toolbox", "devops-toolbox", "devops-toolbox/devops-toolbox-gui.py"),
    Tool("qgis-installer", "qgis-installer", "qgis-installer/qgis-installer-gui.py"),
    Tool("shortcuts", "toolkit-shortcuts", "shortcuts/shortcuts-gui.py"),
)


def get(tool_id: str) -> Tool:
    for tool in TOOLS:
        if tool.id == tool_id:
            return tool
    raise ToolkitError("unknown_application", name=tool_id)


def launch_command(tool: Tool, which: Callable = shutil.which) -> Optional[list]:
    installed = which(tool.command)
    if installed:
        return [installed]
    script = paths.REPO_ROOT / tool.script
    return [sys.executable, str(script)] if script.is_file() else None


def launch(tool_id: str, start: Callable = runner.start_detached) -> int:
    command = launch_command(get(tool_id))
    if not command:
        raise ToolkitError("cannot_launch", name=tool_id)
    return start(command)
