"""Errors carry a stable code and parameters; the UI turns them into the user's language."""
from __future__ import annotations


class ToolkitError(Exception):
    def __init__(self, code: str, **params):
        self.code = code
        self.params = params
        super().__init__(code + (" " + ", ".join(f"{k}={v}" for k, v in params.items()) if params else ""))


class UnsupportedOperation(ToolkitError):
    def __init__(self, provider: str, operation: str):
        super().__init__("unsupported_operation", provider=provider, operation=operation)
