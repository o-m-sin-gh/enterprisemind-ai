"""Ranking metrics for retrieval evaluation.

Each retrieved item (a chunk) is represented by the SET of labelled units it covers (here:
(doc_id, section) keys), because one chunk can span several sections and one section can be
split across chunks. ``relevant`` maps each relevant unit to a graded relevance (1 or 2).

- Hit@k: did at least one relevant unit appear in the top k?
- Recall@k: what fraction of all relevant units appeared in the top k?
- Precision@k: what fraction of the top-k items cover at least one relevant unit?
- Reciprocal rank: 1 / rank of the first relevant item (0 if none); MRR is its mean.
- nDCG@k: discounted cumulative gain normalised by the best possible ordering. An item's
  gain is (2^grade - 1) for the best relevant unit it covers that was NOT already credited
  higher up, so returning the same section twice earns nothing the second time.
"""

from __future__ import annotations

import math
from collections.abc import Hashable, Sequence

Item = frozenset[Hashable] | set[Hashable]


def hit_at_k(ranked: Sequence[Item], relevant: dict, k: int) -> float:
    return float(any(item & relevant.keys() for item in ranked[:k]))


def recall_at_k(ranked: Sequence[Item], relevant: dict, k: int) -> float:
    if not relevant:
        raise ValueError("recall is undefined without relevant items")
    found = set().union(*ranked[:k]) & relevant.keys() if ranked[:k] else set()
    return len(found) / len(relevant)


def precision_at_k(ranked: Sequence[Item], relevant: dict, k: int) -> float:
    if k <= 0:
        raise ValueError("k must be positive")
    return sum(1 for item in ranked[:k] if item & relevant.keys()) / k


def reciprocal_rank(ranked: Sequence[Item], relevant: dict, k: int | None = None) -> float:
    for i, item in enumerate(ranked[:k] if k else ranked, start=1):
        if item & relevant.keys():
            return 1.0 / i
    return 0.0


def ndcg_at_k(ranked: Sequence[Item], relevant: dict, k: int) -> float:
    if not relevant:
        raise ValueError("nDCG is undefined without relevant items")
    credited: set = set()
    dcg = 0.0
    for i, item in enumerate(ranked[:k], start=1):
        new = [u for u in item if u in relevant and u not in credited]
        if new:
            best = max(new, key=lambda u: relevant[u])
            credited.add(best)
            dcg += (2 ** relevant[best] - 1) / math.log2(i + 1)
    ideal = sorted(relevant.values(), reverse=True)[:k]
    idcg = sum((2**g - 1) / math.log2(i + 1) for i, g in enumerate(ideal, start=1))
    return dcg / idcg if idcg else 0.0


def percentile(values: Sequence[float], p: float) -> float:
    """Nearest-rank percentile (p in [0, 100])."""
    if not values:
        raise ValueError("no values")
    ordered = sorted(values)
    rank = max(1, math.ceil(p / 100 * len(ordered)))
    return ordered[rank - 1]
