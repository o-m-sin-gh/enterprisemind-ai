"""Intent classifiers with a common interface: fit / predict_proba / save / load.

* tfidf_lr   : word (1-2) + char (2-5) TF-IDF → multinomial Logistic Regression
* tfidf_svc  : same features → LinearSVC, probability via Platt-style calibration (3-fold)
* minilm_lr  : frozen all-MiniLM-L6-v2 sentence embeddings → Logistic Regression
* distilbert : distilbert-base-uncased fine-tuned end to end (see intent/finetune.py)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol

import joblib
import numpy as np

from enterprisemind.intent.dataset import LABELS


class IntentModel(Protocol):
    name: str
    labels: tuple[str, ...]

    def predict_proba(self, texts: list[str]) -> np.ndarray: ...


def _tfidf_features():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.pipeline import FeatureUnion

    return FeatureUnion(
        [
            ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)),
        ]
    )


class SklearnIntent:
    def __init__(self, name: str, pipeline=None) -> None:
        self.name = name
        self.labels = LABELS
        self.pipeline = pipeline

    @classmethod
    def tfidf_lr(cls, C: float = 8.0) -> SklearnIntent:
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import Pipeline

        # scikit-learn >= 1.10 takes the regularisation strength alpha (= 1 / C) instead of C.
        clf = LogisticRegression(alpha=1.0 / C, max_iter=2000, class_weight="balanced")
        return cls("tfidf_lr", Pipeline([("features", _tfidf_features()), ("clf", clf)]))

    @classmethod
    def tfidf_svc(cls, C: float = 1.0) -> SklearnIntent:
        from sklearn.calibration import CalibratedClassifierCV
        from sklearn.pipeline import Pipeline
        from sklearn.svm import LinearSVC

        svc = LinearSVC(C=C, class_weight="balanced")
        clf = CalibratedClassifierCV(svc, cv=3, method="sigmoid")
        return cls("tfidf_svc", Pipeline([("features", _tfidf_features()), ("clf", clf)]))

    def fit(self, texts: list[str], labels: list[str]) -> SklearnIntent:
        y = [LABELS.index(label) for label in labels]
        self.pipeline.fit(texts, y)
        return self

    def predict_proba(self, texts: list[str]) -> np.ndarray:
        p = self.pipeline.predict_proba(texts)
        out = np.zeros((len(texts), len(LABELS)))
        out[:, self.pipeline.classes_] = p  # align columns with LABELS
        return out

    def save(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.pipeline, path / "model.joblib")
        (path / "meta.json").write_text(json.dumps({"name": self.name, "labels": LABELS}))

    @classmethod
    def load(cls, path: Path) -> SklearnIntent:
        meta = json.loads((path / "meta.json").read_text())
        return cls(meta["name"], joblib.load(path / "model.joblib"))


class EmbeddingIntent:
    """Frozen sentence embeddings + logistic regression: a middle ground between sparse
    features and full fine-tuning."""

    def __init__(self, encoder, C: float = 4.0, clf=None) -> None:
        from sklearn.linear_model import LogisticRegression

        self.name = "minilm_lr"
        self.labels = LABELS
        self.encoder = encoder
        self.clf = clf or LogisticRegression(alpha=1.0 / C, max_iter=2000, class_weight="balanced")

    def fit(self, texts: list[str], labels: list[str]) -> EmbeddingIntent:
        self.clf.fit(self.encoder.encode(texts), [LABELS.index(x) for x in labels])
        return self

    def predict_proba(self, texts: list[str]) -> np.ndarray:
        p = self.clf.predict_proba(self.encoder.encode(texts))
        out = np.zeros((len(texts), len(LABELS)))
        out[:, self.clf.classes_] = p
        return out

    def save(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.clf, path / "clf.joblib")
        meta = {"name": self.name, "labels": LABELS, "encoder": self.encoder.model_id}
        (path / "meta.json").write_text(json.dumps(meta))

    @classmethod
    def load(cls, path: Path, encoder) -> EmbeddingIntent:
        return cls(encoder, clf=joblib.load(path / "clf.joblib"))


class TransformerIntent:
    """A fine-tuned sequence-classification transformer saved with save_pretrained."""

    def __init__(self, path: Path, device: str = "cpu", max_length: int = 64) -> None:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.name = "distilbert"
        self.labels = LABELS
        self.device = device
        self.max_length = max_length
        self.tok = AutoTokenizer.from_pretrained(path)
        self.model = AutoModelForSequenceClassification.from_pretrained(path).to(device).eval()
        self._torch = torch

    def predict_proba(self, texts: list[str], batch_size: int = 64) -> np.ndarray:
        torch = self._torch
        out = []
        with torch.no_grad():
            for i in range(0, len(texts), batch_size):
                enc = self.tok(
                    texts[i : i + batch_size],
                    padding=True,
                    truncation=True,
                    max_length=self.max_length,
                    return_tensors="pt",
                ).to(self.device)
                out.append(torch.softmax(self.model(**enc).logits, dim=-1).cpu().numpy())
        return np.concatenate(out) if out else np.zeros((0, len(LABELS)))


def load_model(path: Path, encoder=None) -> IntentModel:
    meta = json.loads((path / "meta.json").read_text())
    if meta["name"] in ("tfidf_lr", "tfidf_svc"):
        return SklearnIntent.load(path)
    if meta["name"] == "minilm_lr":
        # Reuse the app's already-loaded encoder only if it is the same model.
        if encoder is None or getattr(encoder, "model_id", None) != meta["encoder"]:
            from enterprisemind.embeddings.encoder import SentenceTransformerEncoder

            encoder = SentenceTransformerEncoder(meta["encoder"])
        return EmbeddingIntent.load(path, encoder)
    if meta["name"] == "distilbert":
        return TransformerIntent(path)
    raise ValueError(f"unknown intent model {meta['name']}")
