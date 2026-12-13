# Retrieval evaluation: methods_dev_comparison

Split: **dev** (45 questions), dataset v1.0, corpus v0.1.0, generated 2026-12-13T13:14:30.259173+00:00.

| Run | Chunks | Trunc. | Hit@5 | Recall@5 | Precision@5 | MRR@10 | nDCG@5 | Recall@1 | Ctx tokens@5 | Mean ms | p95 ms | Leaks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| semantic | 204 | 0 | 0.975 | 0.852 | 0.285 | 0.859 | 0.805 | 0.542 | 225.4 | 21.56 | 31.91 | 0 |
| bm25 | 204 | 0 | 0.925 | 0.769 | 0.240 | 0.803 | 0.728 | 0.533 | 207.1 | 9.12 | 10.83 | 0 |
| fts | 204 | 0 | 0.825 | 0.694 | 0.220 | 0.632 | 0.580 | 0.350 | 246.5 | 9.78 | 13.28 | 0 |
| hybrid[k=60,cand=10] | 204 | 0 | 1.000 | 0.890 | 0.290 | 0.863 | 0.809 | 0.554 | 225.7 | 26.84 | 31.8 | 0 |
| hybrid_fts[k=60,cand=10] | 204 | 0 | 0.975 | 0.844 | 0.270 | 0.805 | 0.757 | 0.492 | 234.1 | 30.01 | 38.42 | 0 |
| semantic_rerank[depth=20] | 204 | 0 | 1.000 | 0.908 | 0.305 | 0.901 | 0.854 | 0.569 | 230.1 | 193.49 | 302.28 | 0 |
| bm25_rerank[depth=20] | 204 | 0 | 0.950 | 0.831 | 0.270 | 0.881 | 0.808 | 0.569 | 223.2 | 150.11 | 285.33 | 0 |
| hybrid_rerank[k=60,cand=10][depth=20] | 204 | 0 | 1.000 | 0.908 | 0.305 | 0.901 | 0.855 | 0.569 | 229.8 | 201.22 | 309.52 | 0 |
| hybrid_fts_rerank[k=60,cand=10][depth=20] | 204 | 0 | 0.975 | 0.896 | 0.305 | 0.900 | 0.847 | 0.569 | 232.3 | 217.05 | 321.49 | 0 |

## semantic: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| ambiguous | 4 | 1.000 | 0.438 | 0.750 | 0.452 |
| exact_fact | 10 | 0.900 | 0.817 | 0.864 | 0.804 |
| multi_section | 7 | 1.000 | 0.833 | 0.786 | 0.782 |
| paraphrase | 10 | 1.000 | 0.933 | 0.950 | 0.886 |
| restricted | 3 | 1.000 | 1.000 | 0.833 | 0.877 |
| versioning | 6 | 1.000 | 1.000 | 0.867 | 0.898 |

Top-1 score (method-specific scale): answerable mean 0.5848 (min 0.2891), unanswerable mean 0.3576 (max 0.5144).

## bm25: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| ambiguous | 4 | 1.000 | 0.438 | 0.875 | 0.495 |
| exact_fact | 10 | 1.000 | 0.833 | 0.870 | 0.823 |
| multi_section | 7 | 0.857 | 0.619 | 0.711 | 0.624 |
| paraphrase | 10 | 0.800 | 0.733 | 0.645 | 0.592 |
| restricted | 3 | 1.000 | 1.000 | 0.833 | 0.877 |
| versioning | 6 | 1.000 | 1.000 | 1.000 | 1.000 |

Top-1 score (method-specific scale): answerable mean 11.6765 (min 5.2589), unanswerable mean 5.842 (max 6.2253).

## fts: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| ambiguous | 4 | 1.000 | 0.521 | 0.875 | 0.582 |
| exact_fact | 10 | 0.800 | 0.750 | 0.639 | 0.646 |
| multi_section | 7 | 0.571 | 0.381 | 0.386 | 0.299 |
| paraphrase | 10 | 0.900 | 0.750 | 0.525 | 0.492 |
| restricted | 3 | 1.000 | 1.000 | 1.000 | 1.000 |
| versioning | 6 | 0.833 | 0.833 | 0.741 | 0.730 |

Top-1 score (method-specific scale): answerable mean 0.65 (min 0.1), unanswerable mean 0.42 (max 0.6).

## hybrid[k=60,cand=10]: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| ambiguous | 4 | 1.000 | 0.438 | 0.875 | 0.500 |
| exact_fact | 10 | 1.000 | 0.917 | 0.925 | 0.866 |
| multi_section | 7 | 1.000 | 0.905 | 0.809 | 0.805 |
| paraphrase | 10 | 1.000 | 0.933 | 0.778 | 0.757 |
| restricted | 3 | 1.000 | 1.000 | 1.000 | 1.000 |
| versioning | 6 | 1.000 | 1.000 | 0.889 | 0.917 |

Top-1 score (method-specific scale): answerable mean 0.0326 (min 0.0317), unanswerable mean 0.0285 (max 0.0323).

## hybrid_fts[k=60,cand=10]: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| ambiguous | 4 | 1.000 | 0.521 | 0.750 | 0.512 |
| exact_fact | 10 | 0.900 | 0.850 | 0.787 | 0.784 |
| multi_section | 7 | 1.000 | 0.691 | 0.790 | 0.675 |
| paraphrase | 10 | 1.000 | 0.933 | 0.820 | 0.782 |
| restricted | 3 | 1.000 | 1.000 | 1.000 | 1.000 |
| versioning | 6 | 1.000 | 1.000 | 0.764 | 0.808 |

Top-1 score (method-specific scale): answerable mean 0.0324 (min 0.0311), unanswerable mean 0.029 (max 0.0328).

## semantic_rerank[depth=20]: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| ambiguous | 4 | 1.000 | 0.583 | 0.875 | 0.590 |
| exact_fact | 10 | 1.000 | 0.917 | 1.000 | 0.938 |
| multi_section | 7 | 1.000 | 0.929 | 0.833 | 0.835 |
| paraphrase | 10 | 1.000 | 0.933 | 0.870 | 0.833 |
| restricted | 3 | 1.000 | 1.000 | 0.833 | 0.877 |
| versioning | 6 | 1.000 | 1.000 | 0.917 | 0.939 |

Top-1 score (method-specific scale): answerable mean 2.5789 (min -10.0793), unanswerable mean -8.5112 (max -2.9727).

## bm25_rerank[depth=20]: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| ambiguous | 4 | 1.000 | 0.438 | 0.875 | 0.488 |
| exact_fact | 10 | 1.000 | 0.917 | 1.000 | 0.938 |
| multi_section | 7 | 1.000 | 0.809 | 0.821 | 0.766 |
| paraphrase | 10 | 0.800 | 0.767 | 0.800 | 0.737 |
| restricted | 3 | 1.000 | 1.000 | 0.833 | 0.877 |
| versioning | 6 | 1.000 | 1.000 | 0.917 | 0.939 |

Top-1 score (method-specific scale): answerable mean 2.5789 (min -10.0793), unanswerable mean -8.372 (max -2.9727).

## hybrid_rerank[k=60,cand=10][depth=20]: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| ambiguous | 4 | 1.000 | 0.667 | 0.875 | 0.641 |
| exact_fact | 10 | 1.000 | 0.917 | 1.000 | 0.938 |
| multi_section | 7 | 1.000 | 0.929 | 0.833 | 0.839 |
| paraphrase | 10 | 1.000 | 0.900 | 0.870 | 0.811 |
| restricted | 3 | 1.000 | 1.000 | 0.833 | 0.877 |
| versioning | 6 | 1.000 | 1.000 | 0.917 | 0.939 |

Top-1 score (method-specific scale): answerable mean 2.5789 (min -10.0793), unanswerable mean -8.372 (max -2.9727).

## hybrid_fts_rerank[k=60,cand=10][depth=20]: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| ambiguous | 4 | 1.000 | 0.667 | 0.875 | 0.641 |
| exact_fact | 10 | 1.000 | 0.917 | 1.000 | 0.938 |
| multi_section | 7 | 1.000 | 1.000 | 0.833 | 0.850 |
| paraphrase | 10 | 0.900 | 0.800 | 0.867 | 0.772 |
| restricted | 3 | 1.000 | 1.000 | 0.833 | 0.877 |
| versioning | 6 | 1.000 | 1.000 | 0.917 | 0.939 |

Top-1 score (method-specific scale): answerable mean 2.5789 (min -10.0793), unanswerable mean -8.372 (max -2.9727).

Metrics are averaged over answerable questions with full access; leaks count questions where a confidential/restricted chunk was returned under employee access. Ctx tokens = mean model tokens in the top-k chunks (what an LLM prompt would carry). Labels are per section, so a chunk spanning many sections counts as relevant if it contains the labelled section: large chunks score well on recall but carry far more irrelevant text, which precision and context tokens expose.
