# Phase 3 tuning sweep (dev split only, 40 scored questions)

All runs: index structure-200-40, all-MiniLM-L6-v2, BM25 k1=1.5 b=0.75,
cross-encoder/ms-marco-MiniLM-L-6-v2, CPU. Values were copied from the evaluator's console output on
2026-12-13; the full per-question detail for the chosen settings is in
[methods_dev_comparison.md](methods_dev_comparison.md). The held-out split was not used.

## Hybrid (semantic + BM25, RRF): constant k and candidates per retriever

| RRF k | Candidates | Hit@5 | Recall@5 | MRR@10 | nDCG@5 | p95 ms |
|---|---|---|---|---|---|---|
| 60 | 30 | 0.975 | 0.860 | 0.858 | 0.799 | 41.9 |
| 10 | 30 | 0.975 | 0.840 | 0.861 | 0.790 | 56.7 |
| 60 | 10 | **1.000** | **0.890** | 0.863 | **0.809** | 46.6 |
| 10 | 10 | 1.000 | 0.881 | 0.863 | 0.802 | 39.8 |

Fewer candidates helped: with 30 per side, BM25's weak tail (FAQ chunks that share only generic
words) earns RRF credit and pushes semantic's good mid-ranked results down.

## Reranking depth (candidates the cross-encoder re-scores)

| Pipeline | Depth | Hit@5 | Recall@5 | MRR@10 | nDCG@5 | p95 ms |
|---|---|---|---|---|---|---|
| semantic + rerank | 10 | 1.000 | 0.904 | 0.902 | 0.846 | 248 |
| semantic + rerank | 20 | 1.000 | 0.908 | 0.901 | 0.854 | 339 |
| semantic + rerank | 30 | 0.975 | 0.873 | 0.899 | 0.839 | 498 |
| semantic + rerank | 50 | 0.975 | 0.860 | 0.899 | 0.833 | 633 |
| hybrid (cand 30) + rerank | 10 | 0.975 | 0.869 | 0.894 | 0.837 | 227 |
| hybrid (cand 30) + rerank | 20 | 0.975 | 0.883 | 0.899 | 0.845 | 403 |
| hybrid (cand 30) + rerank | 30 | 0.975 | 0.869 | 0.899 | 0.838 | 500 |
| hybrid (cand 30) + rerank | 50 | 0.975 | 0.869 | 0.899 | 0.838 | 763 |
| hybrid (cand 10) + rerank | 20 | **1.000** | **0.908** | **0.901** | **0.855** | 361 |
| hybrid-FTS (cand 10) + rerank | 20 | 0.975 | 0.896 | 0.900 | 0.847 | 385 |

A deeper candidate list did not help: the general-purpose MS MARCO reranker sometimes promotes
a wordy, loosely related chunk once more of them are in the pool. Latency grows roughly linearly
with depth, as it should (one transformer pass per pair).

**Chosen:** hybrid (semantic + BM25), RRF k = 60, 10 candidates per retriever, cross-encoder
rerank of the top 20. On dev it ties semantic + rerank (nDCG@5 0.855 vs 0.854, one question
is worth 0.025) at about the same latency. It was kept because the keyword side guarantees exact
identifier matches enter the candidate pool even when the embedding misses them; that is a
design argument, not something this dev set proves.
