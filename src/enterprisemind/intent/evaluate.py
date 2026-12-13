"""Classification metrics for intent models."""

from __future__ import annotations

import time

import numpy as np

from enterprisemind.intent.dataset import LABELS, Example


def evaluate(model, rows: list[Example], threshold: float | None = None) -> dict:
    from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
    from sklearn.metrics import precision_recall_fscore_support as prfs

    texts = [r.text for r in rows]
    y = np.array([LABELS.index(r.label) for r in rows])
    t0 = time.perf_counter()
    proba = model.predict_proba(texts)
    batch_ms = (time.perf_counter() - t0) * 1000
    single = []
    for t in texts[:30]:  # per-request latency, as the API sees it
        s = time.perf_counter()
        model.predict_proba([t])
        single.append((time.perf_counter() - s) * 1000)
    pred = proba.argmax(1)
    conf = proba.max(1)
    p, r, f, n = prfs(y, pred, labels=range(len(LABELS)), average=None, zero_division=0)
    present = sorted(set(y.tolist()))
    out = {
        "n": len(rows),
        "accuracy": round(accuracy_score(y, pred), 4),
        "macro_f1": round(f1_score(y, pred, labels=present, average="macro", zero_division=0), 4),
        "per_class": {
            LABELS[i]: {
                "precision": round(p[i], 3),
                "recall": round(r[i], 3),
                "f1": round(f[i], 3),
                "support": int(n[i]),
            }
            for i in range(len(LABELS))
            if n[i]
        },  # fmt: skip
        "confusion_matrix": confusion_matrix(y, pred, labels=range(len(LABELS))).tolist(),
        "ece": round(_ece(conf, pred == y), 4),
        "latency_ms": {
            "per_query_median": round(float(np.median(single)), 2) if single else None,
            "batch_total": round(batch_ms, 1),
        },
        "errors": [
            {
                "text": texts[i],
                "label": LABELS[y[i]],
                "pred": LABELS[pred[i]],
                "confidence": round(float(conf[i]), 3),
            }
            for i in np.where(pred != y)[0]
        ],  # fmt: skip
    }
    if threshold is not None:
        keep = conf >= threshold
        out["routing"] = {
            "threshold": threshold,
            "coverage": round(float(keep.mean()), 4),
            "accuracy_when_confident": round(float((pred[keep] == y[keep]).mean()), 4)
            if keep.any()
            else None,
        }
    out["_conf"] = conf.tolist()
    out["_correct"] = (pred == y).tolist()
    return out


def _ece(conf: np.ndarray, correct: np.ndarray, bins: int = 10) -> float:
    """Expected calibration error: average |confidence - accuracy| over confidence bins."""
    edges = np.linspace(0, 1, bins + 1)
    total = 0.0
    for lo, hi in zip(edges[:-1], edges[1:], strict=True):
        m = (conf > lo) & (conf <= hi)
        if m.any():
            total += m.mean() * abs(conf[m].mean() - correct[m].mean())
    return float(total)
