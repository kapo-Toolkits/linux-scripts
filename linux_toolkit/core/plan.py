"""A plan is what will be run, written down before anything runs, so that it can be shown and confirmed."""
from __future__ import annotations

import shlex
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Step:
    argv: tuple
    privileged: bool = False
    env: tuple = ()                     # ((name, value), ...) added to the command's environment
    timeout: int = 3600                 # seconds; not enforced on administrator steps (see runner)

    def __post_init__(self):
        if not self.argv or not all(isinstance(a, str) and "\0" not in a for a in self.argv):
            raise ValueError("a step needs an argument list of plain strings")

    def display(self) -> str:
        words = [f"{k}={shlex.quote(v)}" for k, v in self.env] + [shlex.quote(a) for a in self.argv]
        if len(self.argv) == 3 and self.argv[:2] == ("sh", "-c"):
            return self.argv[2].strip()
        return " ".join(words)


def script_step(script: str, privileged: bool, timeout: int = 3600) -> Step:
    """A shell script written by the toolkit's own reviewed recipes. Never build one from catalog or user text."""
    return Step(("sh", "-c", script), privileged=privileged, timeout=timeout)


@dataclass
class Plan:
    operation: str                      # install, uninstall, update, repair, refresh
    target: str                         # what it is about: an application id or a title
    source: str                         # apt, flatpak, recipe ... shown to the user, never substituted
    steps: list = field(default_factory=list)
    details: dict = field(default_factory=dict)      # version, file, sha256, fingerprint, packages, script ...

    @property
    def privileged(self) -> bool:
        return any(s.privileged for s in self.steps)

    def preview(self) -> str:
        return "\n\n".join(("# as administrator\n" if s.privileged else "# as you\n") + s.display() for s in self.steps)
