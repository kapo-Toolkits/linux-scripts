"""Where Linux Toolkit keeps its files (XDG base directories)."""
from __future__ import annotations

import os
from pathlib import Path

APP_DIR = "linux-toolkit"
PACKAGE_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = PACKAGE_ROOT.parent


def _xdg(variable: str, default: str) -> Path:
    value = os.environ.get(variable, "")
    base = Path(value) if os.path.isabs(value) else Path.home() / default
    return base / APP_DIR


def config_dir() -> Path:
    return _xdg("XDG_CONFIG_HOME", ".config")


def data_dir() -> Path:
    return _xdg("XDG_DATA_HOME", ".local/share")


def state_dir() -> Path:
    return _xdg("XDG_STATE_HOME", ".local/state")


def component_dir(name: str) -> Path | None:
    """A folder of the toolkit that V2 reuses (installer, common, qgis-installer, printhub ...): next to the
    package in a checkout. None when this copy does not have it."""
    path = REPO_ROOT / name
    return path if path.is_dir() else None
