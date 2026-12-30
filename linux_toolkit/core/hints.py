"""Why a command failed, for the few failures the user can fix and the output alone does not explain."""
from __future__ import annotations

import re

_HINTS = (
    ("tasks.hint_conflict", r"failed to commit transaction \(conflicting files\)|^\S+: /\S+ exists in filesystem"),
    ("tasks.hint_stale", r"failed retrieving file .*error: 404|error: failed to commit transaction \(failed to retrieve some files\)"),
)


def failure_hint(output: str) -> str:
    """A translation key, "" when nothing is recognised."""
    return next((key for key, pattern in _HINTS if re.search(pattern, output, re.M)), "")
