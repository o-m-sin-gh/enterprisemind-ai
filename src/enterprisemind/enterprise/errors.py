from __future__ import annotations


class ServiceError(Exception):
    """A business-rule or permission failure. ``code`` is stable; ``message`` is safe to show
    to the user and to the model (no internals, no other employees' data)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
