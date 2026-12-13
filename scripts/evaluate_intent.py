"""Evaluate trained intent models on held-out splits: test, challenge and external.

Run ONCE after the model and thresholds were fixed on dev (docs/DECISIONS.md D-029/D-030).
Writes reports/intent/final_evaluation.{json,md}.

    python scripts\\evaluate_intent.py
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from enterprisemind.config import PROJECT_ROOT, get_settings
from enterprisemind.intent.dataset import LABELS, read_jsonl
from enterprisemind.intent.evaluate import evaluate
from enterprisemind.intent.models import load_model
from enterprisemind.intent.router import IntentRouter

DATA = PROJECT_ROOT / "data" / "intent_dataset" / "v1"
ART = PROJECT_ROOT / "artifacts" / "intent"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="tfidf_lr,tfidf_svc,minilm_lr,distilbert")
    ap.add_argument("--splits", default="test,challenge,external")
    ap.add_argument("--out", type=Path, default=PROJECT_ROOT / "reports" / "intent")
    args = ap.parse_args(argv)
    st = get_settings()
    results: dict = {}
    for name in args.models.split(","):
        model = load_model(ART / name)
        results[name] = {}
        router = IntentRouter(model, st.intent_threshold, st.intent_shortcircuit_threshold,
                              st.intent_escalation_floor)  # fmt: skip
        for split in args.splits.split(","):
            rows = read_jsonl(DATA / f"{split}.jsonl")
            r = evaluate(model, rows, threshold=st.intent_threshold)
            r.pop("_conf"), r.pop("_correct")
            routes = [router.classify(e.text) for e in rows]
            esc = [i for i, e in enumerate(rows) if e.label == "escalation"]
            wrong_sc = sum(
                res.route in ("smalltalk", "decline")
                and e.label not in ("smalltalk", "out_of_scope")
                for res, e in zip(routes, rows, strict=True)
            )
            r["routing_safety"] = {
                "escalation_flagged": f"{sum(routes[i].escalation_flag for i in esc)}/{len(esc)}",
                "false_escalation_flags": sum(
                    res.escalation_flag and e.label != "escalation"
                    for res, e in zip(routes, rows, strict=True)
                ),
                "wrong_short_circuits": wrong_sc,
            }
            results[name][split] = r
            print(f"{name:10} {split:9} acc={r['accuracy']:.3f} macro-F1={r['macro_f1']:.3f} "
                  f"safety={r['routing_safety']}", flush=True)  # fmt: skip
    args.out.mkdir(parents=True, exist_ok=True)
    rep = {"labels": LABELS, "thresholds": {"general": st.intent_threshold,
           "shortcircuit": st.intent_shortcircuit_threshold,
           "escalation_floor": st.intent_escalation_floor}, "results": results}  # fmt: skip
    (args.out / "final_evaluation.json").write_text(json.dumps(rep, indent=2, default=_np), "utf-8")
    (args.out / "final_evaluation.md").write_text(_md(rep), "utf-8")
    return 0


def _np(o):
    return o.item() if isinstance(o, np.generic) else str(o)


def _md(rep: dict) -> str:
    lines = ["# Intent classifiers: final evaluation (run once)", "",
             f"Thresholds: {rep['thresholds']}.", "",
             "| Model | Split | n | Accuracy | Macro-F1 | Escalation flagged | False esc. flags | "
             "Wrong short-circuits | Coverage@thr | Acc when confident |",
             "|---|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for m, splits in rep["results"].items():
        for sp, r in splits.items():
            s, rt = r["routing_safety"], r.get("routing", {})
            lines.append(
                f"| {m} | {sp} | {r['n']} | {r['accuracy']:.3f} | {r['macro_f1']:.3f} | "
                f"{s['escalation_flagged']} | {s['false_escalation_flags']} | "
                f"{s['wrong_short_circuits']} | {rt.get('coverage')} | "
                f"{rt.get('accuracy_when_confident')} |"
            )
    for m, splits in rep["results"].items():
        for sp, r in splits.items():
            lines += ["", f"## {m} / {sp}", "", "Confusion matrix (rows = true, cols = predicted, "
                      f"order {', '.join(LABELS)}):", ""]  # fmt: skip
            lines += ["    " + " ".join(f"{v:3d}" for v in row) for row in r["confusion_matrix"]]
            if r["errors"]:
                lines += ["", "Errors:", ""]
                lines += [f"- \"{e['text']}\": {e['label']} → {e['pred']} ({e['confidence']})"
                          for e in r["errors"]]  # fmt: skip
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
