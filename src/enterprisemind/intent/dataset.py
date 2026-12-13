"""Intent dataset: group-wise splitting, train-only augmentation, leakage checks.

Seeds are hand-written groups of paraphrases (data/intent_dataset/seeds_v1.yaml). A group is
the unit of splitting, so no paraphrase (or augmented copy) of a test utterance is ever
trained on. Augmentation is applied to the TRAIN split only, so dev/test stay natural.
"""

from __future__ import annotations

import json
import random
import re
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

LABELS = (
    "knowledge_question",
    "it_troubleshooting",
    "it_action",
    "hr_action",
    "escalation",
    "smalltalk",
    "out_of_scope",
)

_PREFIXES = ["hi, ", "hey, ", "quick question: ", "hello team, ", "please help: ", "urgent: "]
_SUFFIXES = [" thanks", " thank you", " pls", " asap", "?", " :)"]


@dataclass(frozen=True)
class Example:
    text: str
    label: str
    group: str
    source: str  # seed | augmented | challenge | external


def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", text.lower()).strip()


def _typo(text: str, rng: random.Random) -> str:
    words = text.split()
    idx = [i for i, w in enumerate(words) if len(w) > 4 and w.isalpha()]
    if not idx:
        return text
    i = rng.choice(idx)
    w = words[i]
    j = rng.randrange(len(w) - 1)
    words[i] = w[:j] + w[j + 1] + w[j] + w[j + 2 :]  # swap two adjacent letters
    return " ".join(words)


def augment(text: str, rng: random.Random, n: int = 2) -> list[str]:
    """Cheap, label-preserving variants: casing/punctuation, polite prefix/suffix, one typo."""
    ops = [
        lambda t: normalize(t),
        lambda t: rng.choice(_PREFIXES) + t[0].lower() + t[1:],
        lambda t: t.rstrip("?.!") + rng.choice(_SUFFIXES),
        lambda t: _typo(t, rng),
    ]
    out: list[str] = []
    for op in rng.sample(ops, k=len(ops)):
        v = op(text)
        if v != text and v not in out:
            out.append(v)
        if len(out) == n:
            break
    return out


def load_seeds(path: Path) -> list[dict]:
    data = yaml.safe_load(path.read_text("utf-8"))
    groups = data["groups"]
    ids = [g["id"] for g in groups]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate group ids in seeds")
    for g in groups:
        if g["label"] not in LABELS:
            raise ValueError(f"{g['id']}: unknown label {g['label']}")
    return groups


def split_groups(
    groups: list[dict], dev: float = 0.15, test: float = 0.15, seed: int = 13
) -> dict[str, list[dict]]:
    """Stratified by label, at group level."""
    rng = random.Random(seed)
    out: dict[str, list[dict]] = {"train": [], "dev": [], "test": []}
    for label in LABELS:
        gs = sorted((g for g in groups if g["label"] == label), key=lambda g: g["id"])
        rng.shuffle(gs)
        n_test = max(1, round(len(gs) * test))
        n_dev = max(1, round(len(gs) * dev))
        out["test"] += gs[:n_test]
        out["dev"] += gs[n_test : n_test + n_dev]
        out["train"] += gs[n_test + n_dev :]
    return out


def expand(groups: list[dict], *, augment_n: int = 0, seed: int = 13) -> list[Example]:
    rng = random.Random(seed)
    rows: list[Example] = []
    for g in groups:
        for t in g["texts"]:
            rows.append(Example(t, g["label"], g["id"], "seed"))
            for v in augment(t, rng, augment_n) if augment_n else []:
                rows.append(Example(v, g["label"], g["id"], "augmented"))
    return rows


def _tokens(text: str) -> set[str]:
    return {w for w in normalize(text).split() if len(w) > 2}


def near_duplicates(
    test: list[Example], train: list[Example], threshold: float = 0.6
) -> list[tuple[str, str, float]]:
    """Test items whose content-word Jaccard similarity to some training item is >= threshold."""
    train_toks = [(_tokens(e.text), e.text) for e in train if e.source == "seed"]
    hits = []
    for e in test:
        a = _tokens(e.text)
        if not a:
            continue
        best = max(
            ((len(a & b) / len(a | b), t) for b, t in train_toks if b),
            default=(0.0, ""),
        )
        if best[0] >= threshold:
            hits.append((e.text, best[1], round(best[0], 3)))
    return hits


def write_jsonl(rows: list[Example], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(asdict(r), ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[Example]:
    with path.open(encoding="utf-8") as f:
        return [Example(**json.loads(line)) for line in f if line.strip()]
