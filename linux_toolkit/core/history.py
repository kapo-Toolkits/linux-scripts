"""What was run, when, and how it ended (SQLite in the state folder)."""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path
from typing import Optional

from . import paths


class History:
    def __init__(self, path: Optional[Path] = None):
        self.path = path or paths.state_dir() / "history.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._lock = threading.Lock()
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS operations (id INTEGER PRIMARY KEY, finished REAL, operation TEXT,"
                       " target TEXT, source TEXT, state TEXT, returncode INTEGER, commands TEXT, output TEXT)")

    def _connect(self):
        return _Closing(sqlite3.connect(self.path, timeout=10))

    def add(self, operation: str, target: str, source: str, state: str, returncode: int, commands: str,
            output: str, when: Optional[float] = None) -> None:
        with self._lock, self._connect() as db:
            db.execute("INSERT INTO operations (finished, operation, target, source, state, returncode, commands, output)"
                       " VALUES (?,?,?,?,?,?,?,?)",
                       (when or time.time(), operation, target, source, state, returncode, commands, output[-8000:]))

    def latest(self, limit: int = 100) -> list:
        with self._lock, self._connect() as db:
            db.row_factory = sqlite3.Row
            rows = db.execute("SELECT * FROM operations ORDER BY id DESC LIMIT ?", (limit,))
            return [dict(r) for r in rows]

    def clear(self) -> None:
        with self._lock, self._connect() as db:
            db.execute("DELETE FROM operations")


class _Closing:
    """sqlite3's own context manager commits but leaves the file open."""

    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self.db

    def __exit__(self, kind, *rest):
        try:
            if kind is None:
                self.db.commit()
        finally:
            self.db.close()
