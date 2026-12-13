"""Retrieval evaluation dataset: schema, loading and integrity checks."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator

from enterprisemind.db.models import AccessLevel

Category = Literal[
    "exact_fact",
    "paraphrase",
    "multi_section",
    "versioning",
    "ambiguous",
    "unanswerable",
    "restricted",
]


class RelevantSection(BaseModel):
    doc_id: str
    section: str
    grade: int = Field(ge=1, le=2)

    @property
    def key(self) -> tuple[str, str]:
        return (self.doc_id, self.section)


class EvalQuestion(BaseModel):
    qid: str
    split: Literal["dev", "heldout"]
    category: Category
    required_access: AccessLevel
    answerable: bool
    question: str = Field(min_length=3)
    relevant: list[RelevantSection]
    key_facts: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> EvalQuestion:
        if self.answerable and not self.relevant:
            raise ValueError(f"{self.qid}: answerable question needs relevant sections")
        if not self.answerable and self.relevant:
            raise ValueError(f"{self.qid}: unanswerable question must have no relevant sections")
        return self


class EvalDataset(BaseModel):
    version: str
    corpus_version: str
    author: str
    questions: list[EvalQuestion]

    @model_validator(mode="after")
    def _unique_ids(self) -> EvalDataset:
        ids = [q.qid for q in self.questions]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate qid")
        return self

    def split(self, name: str) -> list[EvalQuestion]:
        if name == "all":
            return list(self.questions)
        return [q for q in self.questions if q.split == name]

    def leakage(self) -> set[tuple[str, str]]:
        """Sections labelled in both dev and held-out questions (should be empty)."""
        dev = {r.key for q in self.split("dev") for r in q.relevant}
        held = {r.key for q in self.split("heldout") for r in q.relevant}
        return dev & held


def load_eval_dataset(path: Path) -> EvalDataset:
    with path.open("r", encoding="utf-8") as fh:
        return EvalDataset.model_validate(yaml.safe_load(fh))
