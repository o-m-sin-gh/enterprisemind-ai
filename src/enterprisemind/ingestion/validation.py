"""Upload validation. Uploaded files are untrusted input.

We validate *before* anything touches the database or disk:
- extension allowlist (never a denylist),
- size bounds,
- content sniffing (a ``.pdf`` must start with the PDF magic bytes; text files must be
  valid UTF-8 without NUL bytes), so a renamed binary is rejected.
The original filename is only stored as metadata; it is never used to build a path.
"""

from __future__ import annotations

import hashlib
from pathlib import PurePath

from enterprisemind.ingestion.errors import ValidationError

PDF_MAGIC = b"%PDF-"
TEXT_TYPES = {".txt", ".md"}


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalise_extension(filename: str) -> str:
    # PurePath handles both "a/b.pdf" and Windows-style names; we only want the suffix.
    return PurePath(filename.replace("\\", "/")).suffix.lower()


def validate_upload(
    filename: str | None,
    data: bytes,
    *,
    allowed_extensions: tuple[str, ...],
    max_bytes: int,
) -> str:
    """Return the normalised extension (e.g. ``".pdf"``) or raise ``ValidationError``."""
    if not filename or not filename.strip():
        raise ValidationError("A filename is required.", code="missing_filename")
    ext = normalise_extension(filename)
    if ext not in allowed_extensions:
        raise ValidationError(
            f"Unsupported file type '{ext or '(none)'}'. Allowed: {', '.join(allowed_extensions)}",
            code="unsupported_type",
        )
    if len(data) == 0:
        raise ValidationError("The file is empty.", code="empty_file")
    if len(data) > max_bytes:
        raise ValidationError(f"File exceeds the {max_bytes} byte limit.", code="file_too_large")
    if ext == ".pdf" and not data.startswith(PDF_MAGIC):
        raise ValidationError("File content is not a PDF.", code="content_type_mismatch")
    if ext in TEXT_TYPES:
        if b"\x00" in data:
            raise ValidationError("Text file contains NUL bytes.", code="content_type_mismatch")
        try:
            data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValidationError(
                "Text files must be UTF-8 encoded.", code="unsupported_encoding"
            ) from exc
    return ext
