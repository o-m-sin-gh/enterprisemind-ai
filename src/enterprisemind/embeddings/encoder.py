"""Embedding encoders.

An embedding maps text to a point in a vector space where similar meanings are close.
all-MiniLM-L6-v2 is a *bi-encoder*: query and passage are encoded independently by the same
6-layer transformer, token vectors are mean-pooled into one 384-d vector, and similarity is
a cheap vector operation. Because passages can be encoded once at indexing time, search is
fast; the price is that query and passage never "see" each other (a cross-encoder, Phase 3,
fixes that at a higher cost).

We L2-normalise every vector, so cosine similarity == dot product and pgvector's cosine
distance (<=>) ranks identically to inner product (<#>).
"""

from __future__ import annotations

import hashlib
import threading
from collections import OrderedDict
from typing import Protocol

import numpy as np

from enterprisemind.ingestion.tokens import HFTokenCounter


class Encoder(Protocol):
    model_id: str
    dimension: int
    max_tokens: int  # content tokens the model reads, excluding special tokens

    def encode(self, texts: list[str], batch_size: int = 32) -> np.ndarray: ...

    def span_tokenizer(self): ...


class SentenceTransformerEncoder:
    """Lazy-loading wrapper around sentence-transformers (CPU by default)."""

    def __init__(
        self,
        model_id: str = "sentence-transformers/all-MiniLM-L6-v2",
        device: str = "cpu",
        query_cache_size: int = 1024,
    ) -> None:
        self.model_id = model_id
        self.device = device
        self._model = None
        self._lock = threading.Lock()
        self._cache: OrderedDict[str, np.ndarray] = OrderedDict()
        self._cache_size = query_cache_size

    def _load(self):
        with self._lock:
            if self._model is None:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(self.model_id, device=self.device)
        return self._model

    @property
    def dimension(self) -> int:
        return int(self._load().get_sentence_embedding_dimension())

    @property
    def max_tokens(self) -> int:
        return int(self._load().max_seq_length) - 2  # minus [CLS] and [SEP]

    def span_tokenizer(self) -> HFTokenCounter:
        return HFTokenCounter(self._load().tokenizer, name=self.model_id)

    def encode(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dimension), dtype=np.float32)
        vecs = self._load().encode(
            texts,
            batch_size=batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return vecs.astype(np.float32)

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()

    def encode_query(self, query: str) -> np.ndarray:
        """Single-query encoding with a small LRU cache (queries repeat in evaluation and UIs).
        Only the query text is cached, so it is safe across users (no results are cached)."""
        key = hashlib.sha256(query.encode("utf-8")).hexdigest()
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
        vec = self.encode([query])[0]
        with self._lock:
            self._cache[key] = vec
            if len(self._cache) > self._cache_size:
                self._cache.popitem(last=False)
        return vec


class HashingEncoder:
    """Deterministic, dependency-free stand-in for tests: a normalised bag of hashed word
    unigrams. It captures word overlap only (no semantics) and must never be used for
    reported metrics."""

    def __init__(self, dimension: int = 64, model_id: str = "test/hashing-encoder") -> None:
        from enterprisemind.ingestion.tokens import RegexTokenCounter

        self.model_id = model_id
        self.dimension = dimension
        self.max_tokens = 254
        self._tok = RegexTokenCounter()

    def span_tokenizer(self):
        return self._tok

    def encode(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        out = np.zeros((len(texts), self.dimension), dtype=np.float32)
        for i, text in enumerate(texts):
            for word in self._tok.tokenize(text.lower()):
                if word.isalnum():
                    h = int(hashlib.md5(word.encode()).hexdigest(), 16)
                    out[i, h % self.dimension] += 1.0
            norm = np.linalg.norm(out[i])
            if norm:
                out[i] /= norm
        return out

    def encode_query(self, query: str) -> np.ndarray:
        return self.encode([query])[0]
