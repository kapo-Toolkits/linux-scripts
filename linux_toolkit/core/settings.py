"""The user's choices, in one small JSON file written atomically."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Optional

from . import paths

THEMES = ("system", "light", "dark")
LANGUAGES = ("en_US", "ka_GE")
DEFAULTS = {"theme": "system", "language": "", "geometry": "", "page": "home"}


def detect_language(environ: Optional[dict] = None) -> str:
    """Georgian when the system speaks Georgian, English otherwise."""
    values = dict(os.environ) if environ is None else environ
    for name in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = values.get(name, "").split(":")[0]
        if value and value not in ("C", "POSIX"):
            return "ka_GE" if value.lower().startswith("ka") else "en_US"
    return "en_US"


class Settings:
    def __init__(self, path: Optional[Path] = None):
        self.path = path or paths.config_dir() / "settings.json"
        self.values = dict(DEFAULTS)
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        if isinstance(saved, dict):
            self.values.update({k: v for k, v in saved.items() if k in DEFAULTS and isinstance(v, str)})
        if self.values["theme"] not in THEMES:
            self.values["theme"] = "system"
        if self.values["language"] not in LANGUAGES:
            self.values["language"] = ""

    def __getitem__(self, key: str) -> str:
        return self.values[key]

    @property
    def language(self) -> str:
        return self.values["language"] or detect_language()

    def set(self, key: str, value: str) -> None:
        if key not in DEFAULTS:
            raise KeyError(key)
        self.values[key] = value
        self.save()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(self.values, out, indent=1)
        os.replace(temporary, self.path)
