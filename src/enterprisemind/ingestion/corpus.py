"""Corpus manifest: the single source of truth for synthetic document metadata.

Every file under ``data/documents/corpus`` must have exactly one manifest entry, which
records department, access level, version and dates. Evaluation datasets reference the
stable ``doc_id`` values from this manifest, never database UUIDs.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

from enterprisemind.db.models import AccessLevel


class ManifestEntry(BaseModel):
    doc_id: str = Field(pattern=r"^DOC-[A-Z]{2,5}-\d{3}$")
    title: str
    filename: str
    department: str
    access_level: AccessLevel
    version: str
    created_on: date
    updated_on: date
    status: str = "active"  # active | superseded
    supersedes: str | None = None
    tags: list[str] = Field(default_factory=list)

    @field_validator("filename")
    @classmethod
    def _plain_name(cls, v: str) -> str:
        if "/" in v or "\\" in v or v.startswith("."):
            raise ValueError("filename must be a plain file name")
        return v

    @model_validator(mode="after")
    def _dates(self) -> ManifestEntry:
        if self.updated_on < self.created_on:
            raise ValueError("updated_on is before created_on")
        return self


class Manifest(BaseModel):
    corpus_version: str
    company: str
    disclaimer: str
    documents: list[ManifestEntry]

    @model_validator(mode="after")
    def _unique(self) -> Manifest:
        ids = [d.doc_id for d in self.documents]
        names = [d.filename for d in self.documents]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate doc_id in manifest")
        if len(names) != len(set(names)):
            raise ValueError("duplicate filename in manifest")
        known = set(ids)
        for d in self.documents:
            if d.supersedes and d.supersedes not in known:
                raise ValueError(f"{d.doc_id} supersedes unknown {d.supersedes}")
        return self


def load_manifest(path: Path) -> Manifest:
    with path.open("r", encoding="utf-8") as fh:
        return Manifest.model_validate(yaml.safe_load(fh))
