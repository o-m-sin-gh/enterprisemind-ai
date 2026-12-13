class IngestionError(Exception):
    """Base class. ``code`` is a stable machine-readable reason stored on failed jobs."""

    code = "ingestion_error"

    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        if code:
            self.code = code


class ValidationError(IngestionError):
    """The upload was rejected before any record was created (bad type, size, encoding)."""

    code = "invalid_upload"


class ParseError(IngestionError):
    """The file was accepted but text extraction failed (corrupted, encrypted, scanned)."""

    code = "parse_failed"
