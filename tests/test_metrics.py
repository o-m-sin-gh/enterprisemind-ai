import math

import pytest

from enterprisemind.evaluation.metrics import (
    hit_at_k,
    ndcg_at_k,
    percentile,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)

A, B, C, X = "A", "B", "C", "X"
REL = {A: 2, B: 1}
RANKED = [frozenset({X}), frozenset({A}), frozenset({X}), frozenset({B, C})]


def test_hit_recall_precision():
    assert hit_at_k(RANKED, REL, 1) == 0.0
    assert hit_at_k(RANKED, REL, 2) == 1.0
    assert recall_at_k(RANKED, REL, 2) == 0.5
    assert recall_at_k(RANKED, REL, 4) == 1.0
    assert precision_at_k(RANKED, REL, 4) == 0.5


def test_reciprocal_rank():
    assert reciprocal_rank(RANKED, REL) == 0.5
    assert reciprocal_rank(RANKED, REL, k=1) == 0.0
    assert reciprocal_rank([frozenset({X})], REL) == 0.0


def test_ndcg_hand_computed():
    dcg = (2**2 - 1) / math.log2(3) + (2**1 - 1) / math.log2(5)
    idcg = (2**2 - 1) / math.log2(2) + (2**1 - 1) / math.log2(3)
    assert ndcg_at_k(RANKED, REL, 4) == pytest.approx(dcg / idcg)
    assert ndcg_at_k([frozenset({A}), frozenset({B})], REL, 2) == pytest.approx(1.0)


def test_ndcg_does_not_double_count_same_unit():
    twice = [frozenset({A}), frozenset({A})]
    once = [frozenset({A}), frozenset({X})]
    assert ndcg_at_k(twice, REL, 2) == ndcg_at_k(once, REL, 2)


def test_undefined_cases_raise():
    with pytest.raises(ValueError):
        recall_at_k(RANKED, {}, 5)
    with pytest.raises(ValueError):
        ndcg_at_k(RANKED, {}, 5)


def test_percentile_nearest_rank():
    vals = list(range(1, 21))
    assert percentile(vals, 95) == 19
    assert percentile(vals, 50) == 10
    assert percentile([7.0], 95) == 7.0
