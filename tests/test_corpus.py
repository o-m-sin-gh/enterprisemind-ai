"""Checks on the synthetic corpus itself: manifest integrity and a full ingestion run."""

import subprocess
import sys
from pathlib import Path

import pytest

from enterprisemind.config import PROJECT_ROOT
from enterprisemind.ingestion.corpus import load_manifest
from enterprisemind.ingestion.pipeline import DocumentMetadataIn

DOCS = PROJECT_ROOT / "data" / "documents"


@pytest.fixture(scope="module")
def built_corpus(tmp_path_factory) -> Path:
    """Render the PDFs into a temp dir and combine them with the committed MD/TXT files."""
    out = tmp_path_factory.mktemp("corpus")
    subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "scripts" / "build_corpus.py"), "--out-dir", str(out)],
        check=True,
        capture_output=True,
    )
    for f in (DOCS / "corpus").iterdir():
        if f.suffix in {".md", ".txt"}:
            (out / f.name).write_bytes(f.read_bytes())
    return out


def test_manifest_is_valid_and_complete():
    m = load_manifest(DOCS / "manifest.yaml")
    assert 20 <= len(m.documents) <= 30
    committed = {f.name for f in (DOCS / "corpus").iterdir() if f.suffix in {".md", ".txt"}}
    pdf_sources = {f.stem + ".pdf" for f in (DOCS / "pdf_sources").glob("*.md")}
    assert {d.filename for d in m.documents} == committed | pdf_sources
    assert {d.access_level.value for d in m.documents} == {
        "public",
        "internal",
        "confidential",
        "restricted",
    }
    assert any(d.status == "superseded" for d in m.documents)


def test_every_document_is_marked_synthetic(built_corpus):
    for f in built_corpus.iterdir():
        if f.suffix in {".md", ".txt"}:
            assert "Synthetic document" in f.read_text(encoding="utf-8"), f.name


def test_pdf_build_is_deterministic(built_corpus, tmp_path):
    subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "build_corpus.py"),
            "--out-dir",
            str(tmp_path),
        ],
        check=True,
        capture_output=True,
    )
    for pdf in tmp_path.glob("*.pdf"):
        assert pdf.read_bytes() == (built_corpus / pdf.name).read_bytes(), pdf.name


def test_full_corpus_ingests(built_corpus, service):
    m = load_manifest(DOCS / "manifest.yaml")
    for d in m.documents:
        res = service.ingest_bytes(
            (built_corpus / d.filename).read_bytes(),
            d.filename,
            DocumentMetadataIn(
                title=d.title,
                department=d.department,
                access_level=d.access_level,
                version=d.version,
                external_id=d.doc_id,
            ),
        )
        assert res.status == "completed", (d.filename, res.error)
        assert res.section_count >= 3, d.filename
