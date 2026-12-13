# Retrieval evaluation: semantic_dev_chunking_comparison

Split: **dev** (45 questions), dataset v1.0, corpus v0.1.0, generated 2026-12-13T12:33:23.379158+00:00.

| Index | Chunks | Trunc. | Hit@5 | Recall@5 | Precision@5 | MRR@10 | nDCG@5 | Recall@1 | Ctx tokens@5 | Mean ms | p95 ms | Leaks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| structure-200-40 | 204 | 0 | 0.975 | 0.852 | 0.285 | 0.859 | 0.805 | 0.542 | 225.4 | 23.33 | 31.36 | 0 |
| structure-200-40-noctx | 204 | 0 | 0.975 | 0.854 | 0.285 | 0.735 | 0.726 | 0.400 | 216.0 | 22.55 | 31.13 | 0 |
| recursive-200-40 | 61 | 0 | 0.950 | 0.887 | 0.320 | 0.808 | 0.780 | 0.546 | 735.7 | 23.03 | 32.99 | 0 |
| fixed-128-32 | 92 | 0 | 0.950 | 0.860 | 0.420 | 0.761 | 0.726 | 0.508 | 565.2 | 23.2 | 32.48 | 0 |
| fixed-256-50 | 46 | 23 | 0.950 | 0.867 | 0.325 | 0.815 | 0.765 | 0.521 | 1014.5 | 22.54 | 31.38 | 0 |
| fixed-512-64 | 26 | 19 | 0.950 | 0.844 | 0.250 | 0.890 | 0.786 | 0.623 | 1668.5 | 24.55 | 39.02 | 0 |

## structure-200-40: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| ambiguous | 4 | 1.000 | 0.438 | 0.750 | 0.452 |
| exact_fact | 10 | 0.900 | 0.817 | 0.864 | 0.804 |
| multi_section | 7 | 1.000 | 0.833 | 0.786 | 0.782 |
| paraphrase | 10 | 1.000 | 0.933 | 0.950 | 0.886 |
| restricted | 3 | 1.000 | 1.000 | 0.833 | 0.877 |
| versioning | 6 | 1.000 | 1.000 | 0.867 | 0.898 |

Top-1 cosine score: answerable mean 0.5848 (min 0.2891), unanswerable mean 0.3576 (max 0.5144).

## structure-200-40-noctx: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| ambiguous | 4 | 1.000 | 0.542 | 0.425 | 0.379 |
| exact_fact | 10 | 0.900 | 0.817 | 0.702 | 0.723 |
| multi_section | 7 | 1.000 | 0.691 | 0.738 | 0.614 |
| paraphrase | 10 | 1.000 | 1.000 | 0.850 | 0.847 |
| restricted | 3 | 1.000 | 1.000 | 0.611 | 0.710 |
| versioning | 6 | 1.000 | 1.000 | 0.867 | 0.898 |

Top-1 cosine score: answerable mean 0.5808 (min 0.2515), unanswerable mean 0.3623 (max 0.499).

## recursive-200-40: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| ambiguous | 4 | 0.750 | 0.458 | 0.333 | 0.321 |
| exact_fact | 10 | 1.000 | 0.917 | 0.833 | 0.858 |
| multi_section | 7 | 1.000 | 0.929 | 0.857 | 0.728 |
| paraphrase | 10 | 0.900 | 0.900 | 0.817 | 0.762 |
| restricted | 3 | 1.000 | 1.000 | 1.000 | 1.000 |
| versioning | 6 | 1.000 | 1.000 | 0.917 | 0.939 |

Top-1 cosine score: answerable mean 0.4702 (min 0.1854), unanswerable mean 0.3313 (max 0.49).

## fixed-128-32: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| ambiguous | 4 | 0.750 | 0.271 | 0.300 | 0.208 |
| exact_fact | 10 | 1.000 | 0.917 | 0.642 | 0.719 |
| multi_section | 7 | 1.000 | 0.881 | 0.905 | 0.721 |
| paraphrase | 10 | 0.900 | 0.900 | 0.814 | 0.744 |
| restricted | 3 | 1.000 | 1.000 | 0.778 | 0.833 |
| versioning | 6 | 1.000 | 1.000 | 1.000 | 1.000 |

Top-1 cosine score: answerable mean 0.4871 (min 0.1905), unanswerable mean 0.3558 (max 0.4929).

## fixed-256-50: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| ambiguous | 4 | 0.750 | 0.333 | 0.531 | 0.313 |
| exact_fact | 10 | 1.000 | 0.917 | 0.883 | 0.866 |
| multi_section | 7 | 1.000 | 1.000 | 0.821 | 0.742 |
| paraphrase | 10 | 0.900 | 0.817 | 0.863 | 0.779 |
| restricted | 3 | 1.000 | 1.000 | 0.750 | 0.810 |
| versioning | 6 | 1.000 | 1.000 | 0.833 | 0.877 |

Top-1 cosine score: answerable mean 0.4294 (min 0.1636), unanswerable mean 0.3273 (max 0.5234).

## fixed-512-64: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| ambiguous | 4 | 0.750 | 0.521 | 0.792 | 0.548 |
| exact_fact | 10 | 1.000 | 0.917 | 0.925 | 0.914 |
| multi_section | 7 | 1.000 | 1.000 | 1.000 | 0.813 |
| paraphrase | 10 | 0.900 | 0.700 | 0.917 | 0.732 |
| restricted | 3 | 1.000 | 1.000 | 0.750 | 0.810 |
| versioning | 6 | 1.000 | 0.917 | 0.792 | 0.779 |

Top-1 cosine score: answerable mean 0.3947 (min 0.1636), unanswerable mean 0.2857 (max 0.4208).

Metrics are averaged over answerable questions with full access; leaks count questions where a confidential/restricted chunk was returned under employee access. Ctx tokens = mean model tokens in the top-k chunks (what an LLM prompt would carry). Labels are per section, so a chunk spanning many sections counts as relevant if it contains the labelled section: large chunks score well on recall but carry far more irrelevant text, which precision and context tokens expose.
