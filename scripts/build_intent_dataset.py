"""Build the intent dataset splits from the hand-written seeds.

Writes data/intent_dataset/v1/{train,dev,test,challenge,external}.jsonl and card.json
(counts, leakage checks). Deterministic (fixed seeds).

    python scripts\\build_intent_dataset.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter

import yaml

from enterprisemind.config import PROJECT_ROOT
from enterprisemind.intent.dataset import (
    LABELS,
    Example,
    expand,
    load_seeds,
    near_duplicates,
    normalize,
    split_groups,
    write_jsonl,
)

DIR = PROJECT_ROOT / "data" / "intent_dataset"
OUT = DIR / "v1"


def main() -> int:
    groups = load_seeds(DIR / "seeds_v1.yaml")
    parts = split_groups(groups)
    splits = {
        "train": expand(parts["train"], augment_n=2),
        "dev": expand(parts["dev"]),
        "test": expand(parts["test"]),
    }
    ch = yaml.safe_load((DIR / "challenge_v1.yaml").read_text("utf-8"))["items"]
    splits["challenge"] = [
        Example(i["text"], i["label"], f"ch{n:03d}", "challenge") for n, i in enumerate(ch, 1)
    ]
    ext = yaml.safe_load((DIR / "external_labels_v1.yaml").read_text("utf-8"))
    qs = yaml.safe_load(
        (PROJECT_ROOT / "data" / "evaluation" / "retrieval_v1.yaml").read_text("utf-8")
    )["questions"]
    splits["external"] = [
        Example(
            q["question"], ext["exceptions"].get(q["qid"], ext["default"]), q["qid"], "external"
        )
        for q in qs
    ]

    # Leakage checks.
    group_sets = {
        k: {e.group for e in v} for k, v in splits.items() if k in ("train", "dev", "test")
    }
    assert not (group_sets["train"] & group_sets["dev"]), "group leakage train/dev"
    assert not (group_sets["train"] & group_sets["test"]), "group leakage train/test"
    assert not (group_sets["dev"] & group_sets["test"]), "group leakage dev/test"
    train_norm = {normalize(e.text) for e in splits["train"]}
    exact = {
        k: sum(normalize(e.text) in train_norm for e in v)
        for k, v in splits.items()
        if k != "train"
    }
    near = {k: near_duplicates(v, splits["train"]) for k, v in splits.items() if k != "train"}

    for k, v in splits.items():
        write_jsonl(v, OUT / f"{k}.jsonl")
    card = {
        "version": "1.0",
        "labels": list(LABELS),
        "counts": {
            k: dict(Counter(e.label for e in v)) | {"total": len(v)} for k, v in splits.items()
        },
        "groups": {k: len(v) for k, v in group_sets.items()},
        "exact_duplicates_of_train": exact,
        "near_duplicates_of_train_jaccard_ge_0.6": {k: len(v) for k, v in near.items()},
        "near_duplicate_examples": {k: v[:5] for k, v in near.items()},
        "notes": "Synthetic, author-written utterances. Splits by paraphrase group; "
        "augmentation (casing, prefix/suffix, one typo) on train only.",
    }
    (OUT / "card.json").write_text(json.dumps(card, indent=2), "utf-8")
    print(
        json.dumps(
            {
                k: card[k]
                for k in (
                    "counts",
                    "exact_duplicates_of_train",
                    "near_duplicates_of_train_jaccard_ge_0.6",
                )
            },
            indent=1,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
