from collections import Counter
from pathlib import Path

import pytest

from enterprisemind.config import PROJECT_ROOT
from enterprisemind.evaluation.dataset import load_eval_dataset
from enterprisemind.ingestion.corpus import load_manifest
from enterprisemind.ingestion.parser import parse_document
from enterprisemind.ingestion.structure import build_sections

DS = PROJECT_ROOT / "data" / "evaluation" / "retrieval_v1.yaml"
DOCS = PROJECT_ROOT / "data" / "documents"


@pytest.fixture(scope="module")
def dataset():
    return load_eval_dataset(DS)


def test_size_and_split(dataset):
    assert len(dataset.questions) >= 50
    assert len(dataset.split("dev")) == 45 and len(dataset.split("heldout")) == 15


def test_no_section_shared_between_dev_and_heldout(dataset):
    assert dataset.leakage() == set()


def test_no_duplicate_question_text(dataset):
    texts = Counter(q.question.lower() for q in dataset.questions)
    assert max(texts.values()) == 1


def test_all_categories_present(dataset):
    cats = {q.category for q in dataset.questions}
    assert cats == {
        "exact_fact",
        "paraphrase",
        "multi_section",
        "versioning",
        "ambiguous",
        "unanswerable",
        "restricted",
    }


def test_labels_point_to_real_sections(dataset, built_corpus):
    manifest = load_manifest(DOCS / "manifest.yaml")
    files = {d.doc_id: d.filename for d in manifest.documents}
    headings: dict[str, set[str]] = {}
    for doc_id, name in files.items():
        p: Path = built_corpus / name
        headings[doc_id] = {
            s.heading for s in build_sections(parse_document(p.read_bytes(), p.suffix).blocks)
        }
    for q in dataset.questions:
        for r in q.relevant:
            assert r.section in headings[r.doc_id], (q.qid, r.doc_id, r.section)


def test_restricted_questions_target_restricted_documents(dataset):
    manifest = {d.doc_id: d for d in load_manifest(DOCS / "manifest.yaml").documents}
    for q in dataset.questions:
        if q.category == "restricted":
            assert all(
                manifest[r.doc_id].access_level.value in {"confidential", "restricted"}
                for r in q.relevant
            )
