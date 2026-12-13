# Retrieval evaluation: methods_heldout_once

Split: **heldout** (15 questions), dataset v1.0, corpus v0.1.0, generated 2026-12-13T13:15:28.418998+00:00.

| Run | Chunks | Trunc. | Hit@5 | Recall@5 | Precision@5 | MRR@10 | nDCG@5 | Recall@1 | Ctx tokens@5 | Mean ms | p95 ms | Leaks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| semantic | 204 | 0 | 1.000 | 0.923 | 0.215 | 0.910 | 0.890 | 0.769 | 236 | 23.78 | 79.42 | 0 |
| bm25 | 204 | 0 | 0.923 | 0.923 | 0.200 | 0.885 | 0.895 | 0.808 | 187.3 | 8.74 | 10.1 | 0 |
| hybrid[k=60,cand=10] | 204 | 0 | 1.000 | 0.962 | 0.231 | 0.910 | 0.914 | 0.808 | 211.9 | 24.77 | 30.64 | 0 |
| semantic_rerank[depth=20] | 204 | 0 | 1.000 | 0.962 | 0.231 | 1.000 | 0.968 | 0.923 | 232.8 | 200.71 | 389.58 | 0 |
| hybrid_rerank[k=60,cand=10][depth=20] | 204 | 0 | 1.000 | 0.962 | 0.231 | 1.000 | 0.968 | 0.923 | 220.1 | 219.33 | 356.08 | 0 |

## semantic: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| exact_fact | 5 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_section | 1 | 1.000 | 0.500 | 1.000 | 0.613 |
| paraphrase | 5 | 1.000 | 1.000 | 0.867 | 0.900 |
| restricted | 1 | 1.000 | 1.000 | 0.500 | 0.631 |
| versioning | 1 | 1.000 | 0.500 | 1.000 | 0.826 |

Top-1 score (method-specific scale): answerable mean 0.5872 (min 0.364), unanswerable mean 0.3287 (max 0.3715).

## bm25: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| exact_fact | 5 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_section | 1 | 0.000 | 0.000 | 0.000 | 0.000 |
| paraphrase | 5 | 1.000 | 1.000 | 0.900 | 0.926 |
| restricted | 1 | 1.000 | 1.000 | 1.000 | 1.000 |
| versioning | 1 | 1.000 | 1.000 | 1.000 | 1.000 |

Top-1 score (method-specific scale): answerable mean 12.4876 (min 5.1682), unanswerable mean 4.6544 (max 7.3066).

## hybrid[k=60,cand=10]: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| exact_fact | 5 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_section | 1 | 1.000 | 0.500 | 0.333 | 0.307 |
| paraphrase | 5 | 1.000 | 1.000 | 0.900 | 0.926 |
| restricted | 1 | 1.000 | 1.000 | 1.000 | 1.000 |
| versioning | 1 | 1.000 | 1.000 | 1.000 | 0.945 |

Top-1 score (method-specific scale): answerable mean 0.0325 (min 0.0306), unanswerable mean 0.0238 (max 0.0313).

## semantic_rerank[depth=20]: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| exact_fact | 5 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_section | 1 | 1.000 | 0.500 | 1.000 | 0.613 |
| paraphrase | 5 | 1.000 | 1.000 | 1.000 | 1.000 |
| restricted | 1 | 1.000 | 1.000 | 1.000 | 1.000 |
| versioning | 1 | 1.000 | 1.000 | 1.000 | 0.964 |

Top-1 score (method-specific scale): answerable mean 2.3195 (min -8.2104), unanswerable mean -10.7422 (max -10.1522).

## hybrid_rerank[k=60,cand=10][depth=20]: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| exact_fact | 5 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_section | 1 | 1.000 | 0.500 | 1.000 | 0.613 |
| paraphrase | 5 | 1.000 | 1.000 | 1.000 | 1.000 |
| restricted | 1 | 1.000 | 1.000 | 1.000 | 1.000 |
| versioning | 1 | 1.000 | 1.000 | 1.000 | 0.964 |

Top-1 score (method-specific scale): answerable mean 2.3195 (min -8.2104), unanswerable mean -10.7422 (max -10.1522).

Metrics are averaged over answerable questions with full access; leaks count questions where a confidential/restricted chunk was returned under employee access. Ctx tokens = mean model tokens in the top-k chunks (what an LLM prompt would carry). Labels are per section, so a chunk spanning many sections counts as relevant if it contains the labelled section: large chunks score well on recall but carry far more irrelevant text, which precision and context tokens expose.
