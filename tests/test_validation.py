import pytest

from enterprisemind.ingestion.errors import ValidationError
from enterprisemind.ingestion.validation import normalise_extension, sha256_hex, validate_upload

ALLOWED = (".pdf", ".txt", ".md")


def check(name, data, max_bytes=1000):
    return validate_upload(name, data, allowed_extensions=ALLOWED, max_bytes=max_bytes)


def test_accepts_supported_types():
    assert check("a.md", b"# hi") == ".md"
    assert check("A.TXT", b"hello") == ".txt"
    assert check("x.pdf", b"%PDF-1.7 ...") == ".pdf"


@pytest.mark.parametrize(
    "name,data,code",
    [
        ("a.exe", b"MZ", "unsupported_type"),
        ("noext", b"hi", "unsupported_type"),
        ("a.docx", b"PK", "unsupported_type"),
        ("", b"hi", "missing_filename"),
        ("a.txt", b"", "empty_file"),
        ("a.pdf", b"not a pdf", "content_type_mismatch"),
        ("a.txt", b"abc\x00def", "content_type_mismatch"),
        ("a.md", "café".encode("latin-1"), "unsupported_encoding"),
    ],
)
def test_rejections(name, data, code):
    with pytest.raises(ValidationError) as exc:
        check(name, data)
    assert exc.value.code == code


def test_size_limit():
    with pytest.raises(ValidationError) as exc:
        check("a.txt", b"x" * 1001)
    assert exc.value.code == "file_too_large"
    assert check("a.txt", b"x" * 1000) == ".txt"


def test_windows_and_traversal_names_only_yield_extension():
    assert normalise_extension(r"C:\Users\me\..\policy.PDF") == ".pdf"
    assert normalise_extension("../../etc/passwd.md") == ".md"


def test_checksum_is_stable_sha256():
    assert sha256_hex(b"abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
