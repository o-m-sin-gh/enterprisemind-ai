"""Train intent classifiers and compare them on the DEV split only.

Saves models to artifacts/intent/<name>/ (git-ignored) and writes
reports/intent/dev_comparison.{json,md}. The test, challenge and external splits are NOT
touched here: use scripts/evaluate_intent.py once the model is chosen.

    python scripts\\train_intent.py                       # all four models
    python scripts\\train_intent.py --models tfidf_lr     # just the fast baseline
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from enterprisemind.config import PROJECT_ROOT
from enterprisemind.embeddings.encoder import SentenceTransformerEncoder
from enterprisemind.intent.dataset import LABELS, read_jsonl
from enterprisemind.intent.evaluate import evaluate
from enterprisemind.intent.finetune import finetune
from enterprisemind.intent.models import EmbeddingIntent, SklearnIntent, TransformerIntent

DATA = PROJECT_ROOT / "data" / "intent_dataset" / "v1"
ART = PROJECT_ROOT / "artifacts" / "intent"
GRID = {"tfidf_lr": [1.0, 4.0, 16.0], "tfidf_svc": [0.25, 1.0, 4.0], "minilm_lr": [1.0, 4.0, 16.0]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="tfidf_lr,tfidf_svc,minilm_lr,distilbert")
    ap.add_argument("--out", type=Path, default=PROJECT_ROOT / "reports" / "intent")
    ap.add_argument("--artifacts", type=Path, default=ART, help="where trained models go")
    args = ap.parse_args(argv)
    train, dev = read_jsonl(DATA / "train.jsonl"), read_jsonl(DATA / "dev.jsonl")
    tx, ty = [e.text for e in train], [e.label for e in train]
    dx, dy = [e.text for e in dev], [e.label for e in dev]
    results = {}
    for name in args.models.split(","):
        t0 = time.perf_counter()
        if name in ("tfidf_lr", "tfidf_svc", "minilm_lr"):
            enc = SentenceTransformerEncoder() if name == "minilm_lr" else None
            best = None
            grid = []
            for C in GRID[name]:
                m = (
                    EmbeddingIntent(enc, C=C)
                    if name == "minilm_lr"
                    else getattr(SklearnIntent, name)(C=C)
                ).fit(tx, ty)
                f1 = evaluate(m, dev)["macro_f1"]
                grid.append({"C": C, "dev_macro_f1": f1})
                if best is None or f1 > best[0]:
                    best = (f1, C, m)
            model, extra = best[2], {"grid": grid, "chosen_C": best[1]}
            model.save(args.artifacts / name)
        else:
            info = finetune(tx, ty, dx, dy, args.artifacts / name)
            model, extra = TransformerIntent(args.artifacts / name), {"finetune": info}
        r = evaluate(model, dev)
        r.pop("_conf"), r.pop("_correct")
        r.update(extra, train_seconds=round(time.perf_counter() - t0, 1))
        results[name] = r
        print(f"{name:10} dev acc={r['accuracy']:.3f} macro-F1={r['macro_f1']:.3f} "
              f"ECE={r['ece']:.3f} latency={r['latency_ms']['per_query_median']}ms "
              f"train={r['train_seconds']}s", flush=True)  # fmt: skip
    args.out.mkdir(parents=True, exist_ok=True)
    prev = args.out / "dev_comparison.json"
    if prev.exists():  # keep results of models not retrained in this run
        results = json.loads(prev.read_text("utf-8"))["results"] | results
    rep = {
        "split": "dev",
        "n": len(dev),
        "train_n": len(train),
        "labels": LABELS,
        "results": results,
    }
    (args.out / "dev_comparison.json").write_text(json.dumps(rep, indent=2), "utf-8")
    (args.out / "dev_comparison.md").write_text(_md(rep), "utf-8")
    return 0


def _md(rep: dict) -> str:
    lines = [
        "# Intent classifiers: dev comparison",
        "",
        f"Train {rep['train_n']} utterances (seeds + train-only augmentation), dev {rep['n']} "
        "(natural, unaugmented, disjoint paraphrase groups).",
        "",
        "| Model | Accuracy | Macro-F1 | ECE | Per-query latency (median ms) | Train s |",
        "|---|---|---|---|---|---|",
    ]
    for n, r in rep["results"].items():
        lines.append(
            f"| {n} | {r['accuracy']:.3f} | {r['macro_f1']:.3f} | {r['ece']:.3f} | "
            f"{r['latency_ms']['per_query_median']} | {r['train_seconds']} |"
        )
    for n, r in rep["results"].items():
        lines += ["", f"## {n}", "", "| Class | P | R | F1 | n |", "|---|---|---|---|---|"]
        for c, m in r["per_class"].items():
            lines.append(f"| {c} | {m['precision']} | {m['recall']} | {m['f1']} | {m['support']} |")
        if r["errors"]:
            lines += ["", "Errors:", ""]
            lines += [f"- \"{e['text']}\": {e['label']} → {e['pred']} ({e['confidence']})"
                      for e in r["errors"]]  # fmt: skip
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
