"""Launchers on the Desktop. The list and the file handling are the V1 tool's own (common/lsshortcuts.py): only
launchers this toolkit made are ever replaced or removed."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from ..core import paths
from ..core.errors import ToolkitError
from . import components


@dataclass(frozen=True)
class Shortcut:
    id: str
    name: str
    source: str                 # "installed", "folder" (runs from this checkout) or "missing"
    on_desktop: bool


def _module():
    return components.load("lsshortcuts", "common")


def folder() -> str:
    return _module().desktop_dir()


def listing(language: str = "en", desktop: Optional[str] = None, **where) -> list:
    """``where`` goes to resolve_exec (which, home, bin_dirs): the tests' fake computer."""
    module = _module()
    desktop = desktop or module.desktop_dir()
    root = str(paths.REPO_ROOT)
    out = []
    for tool in module.TOOLS:
        kind, _line = module.resolve_exec(tool, root, **where)
        on = module.os.path.exists(module.os.path.join(desktop, tool["file"]))
        out.append(Shortcut(tool["id"], tool["name"].get(language, tool["name"]["en"]), kind or "missing", on))
    return out


def _tool(shortcut_id: str) -> dict:
    for tool in _module().TOOLS:
        if tool["id"] == shortcut_id:
            return tool
    raise ToolkitError("unknown_application", name=shortcut_id)


def add(ids: list, desktop: Optional[str] = None, **where) -> list:
    """-> [(id, "added" | "missing" | "foreign", path or None)]"""
    module = _module()
    desktop = desktop or module.desktop_dir()
    try:
        return [(i, *module.add_shortcut(_tool(i), str(paths.REPO_ROOT), desktop, **where)) for i in ids]
    except OSError as exc:
        raise ToolkitError("shortcut_failed", reason=str(exc)) from exc


def remove(ids: list, desktop: Optional[str] = None) -> list:
    """-> [(id, "removed" | "absent" | "foreign", path)]"""
    module = _module()
    desktop = desktop or module.desktop_dir()
    try:
        return [(i, module.remove_shortcut(_tool(i), desktop), module.os.path.join(desktop, _tool(i)["file"])) for i in ids]
    except OSError as exc:
        raise ToolkitError("shortcut_failed", reason=str(exc)) from exc
