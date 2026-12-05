"""One rotating log file in the state folder."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

from . import paths


def setup(directory: Optional[Path] = None) -> Path:
    directory = directory or paths.state_dir()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = directory / "linux-toolkit.log"
    logger = logging.getLogger("linux_toolkit")
    for old in list(logger.handlers):
        logger.removeHandler(old)
        old.close()
    handler = RotatingFileHandler(target, maxBytes=512 * 1024, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return target
