# Retrieval evaluation: semantic_heldout_structure-200-40

Split: **heldout** (15 questions), dataset v1.0, corpus v0.1.0, generated 2026-12-13T12:33:44.627174+00:00.

| Index | Chunks | Trunc. | Hit@5 | Recall@5 | Precision@5 | MRR@10 | nDCG@5 | Recall@1 | Ctx tokens@5 | Mean ms | p95 ms | Leaks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| structure-200-40 | 204 | 0 | 1.000 | 0.923 | 0.215 | 0.910 | 0.890 | 0.769 | 236 | 21.68 | 29.82 | 0 |

## structure-200-40: by category

| Category | n | Hit@5 | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|---|---|
| exact_fact | 5 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_section | 1 | 1.000 | 0.500 | 1.000 | 0.613 |
| paraphrase | 5 | 1.000 | 1.000 | 0.867 | 0.900 |
| restricted | 1 | 1.000 | 1.000 | 0.500 | 0.631 |
| versioning | 1 | 1.000 | 0.500 | 1.000 | 0.826 |

Top-1 cosine score: answerable mean 0.5872 (min 0.364), unanswerable mean 0.3287 (max 0.3715).

Metrics are averaged over answerable questions with full access; leaks count questions where a confidential/restricted chunk was returned under employee access. Ctx tokens = mean model tokens in the top-k chunks (what an LLM prompt would carry). Labels are per section, so a chunk spanning many sections counts as relevant if it contains the labelled section: large chunks score well on recall but carry far more irrelevant text, which precision and context tokens expose.
