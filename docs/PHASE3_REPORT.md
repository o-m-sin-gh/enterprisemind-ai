# Phase 3 Report: Hybrid Retrieval and Reranking

Date: 2026-12-13 · Status: **complete** (acceptance criteria below)

## 1. Features implemented

- **Keyword retrieval, two ways** (`src/enterprisemind/retrieval/keyword.py`):
  - `BM25Retriever`: Okapi BM25 (k1 = 1.5, b = 0.75) over an in-memory inverted index built
    from the chunks of a retrieval index (context line + content, the same text the embedding
    saw). Cached per index and rebuilt automatically when chunks change.
  - `PgFullTextRetriever`: PostgreSQL full-text search with `to_tsvector('english', …)`, a GIN
    expression index (migration `0003`), OR-ed query lexemes and `ts_rank_cd` ranking.
  - Both score **only chunks permitted by the same SQL filters** as semantic search.
- **Text analysis** (`retrieval/text_analysis.py`): tokeniser that keeps identifiers whole
  and split ("VPN-809" → `vpn-809`, `vpn`, `809`), stop words, conservative stemming that
  never touches codes like "P1".
- **Hybrid retrieval** (`retrieval/hybrid.py`): semantic and keyword candidates fused with
  Reciprocal Rank Fusion, `1 / (k + rank)`, k = 60, 10 candidates per retriever.
- **Cross-encoder reranking**: `cross-encoder/ms-marco-MiniLM-L-6-v2` re-scores the top 20
  candidates of any retriever and returns the best k. Reranking can only reorder, never add,
  so access filtering is preserved.
- **Shared retrieval base** (`retrieval/base.py`): one `SearchResult` shape (now with a
  `method` field) for every retriever, so the API, the evaluator and Phase 4 can swap them.
- **API**: `POST /api/v1/search` (configured default pipeline, `EM_RETRIEVAL_PIPELINE`,
  default `hybrid_rerank`), `POST /api/v1/search/keyword` (`method`: bm25 | fts),
  `POST /api/v1/search/hybrid` (`rerank`, `keyword_method`, `candidates`).
- **Evaluator**: `scripts/evaluate_retrieval.py --methods …` compares retrieval methods on one
  index with `--rrf-k`, `--candidates`, `--rerank-depth`.

## 2. Files created or modified

```
NEW  src/enterprisemind/retrieval/{base,keyword,text_analysis,hybrid}.py
NEW  migrations/versions/0003_phase3_fulltext_index.py
NEW  tests/test_text_analysis.py, tests/test_hybrid.py
NEW  docs/PHASE3_REPORT.md, reports/retrieval/{methods_dev_comparison,methods_heldout_once}.{md,json},
     reports/retrieval/hybrid_dev_tuning.md
MOD  src/enterprisemind/retrieval/semantic.py (now built on base.py), src/enterprisemind/config.py,
     src/enterprisemind/db/models.py (FTS index, PostgreSQL only), migrations/env.py,
     backend/app/{state.py, api/search.py, schemas/search.py}, scripts/evaluate_retrieval.py,
     tests/{conftest.py, test_api_search.py, test_postgres_integration.py, test_model_encoder.py},
     configs/retrieval.yaml, .env.example, docker-compose.yml, README.md, docs/*, reports/RESULTS.md
```

## 3. Commands (Windows PowerShell)

```powershell
.\.venv\Scripts\Activate.ps1
pip install --no-deps -e .
docker compose up -d db
alembic upgrade head                        # applies 0003 (GIN full-text index)

# Compare methods on the dev split (downloads the cross-encoder, ~90 MB, on first run)
python scripts\evaluate_retrieval.py --split dev --methods semantic,bm25,fts,hybrid,hybrid_fts,semantic_rerank,bm25_rerank,hybrid_rerank,hybrid_fts_rerank --run-name methods_dev_comparison

uvicorn app.main:app --app-dir backend --reload

$body = @{ query = "What is the first response time for a P1 incident?"; top_k = 3 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/search -ContentType "application/json" -Body $body
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/search/keyword -ContentType "application/json" -Body $body

# Tests
pytest                                                    # SQLite, no model download
$env:EM_RUN_MODEL_TESTS = "1"; pytest -m model            # real MiniLM + cross-encoder
$env:TEST_DATABASE_URL = "postgresql+psycopg://enterprisemind:change-me-locally@localhost:5432/enterprisemind_test"; pytest -m integration
```

## 4. Expected behaviour

- `/api/v1/search` returns hits with `method: "hybrid(semantic+bm25)+rerank"`; the score is the
  cross-encoder logit (higher is better, unbounded), and `timings_ms` breaks down semantic,
  keyword, fusion and rerank time.
- `/api/v1/search/keyword` returns only chunks that share at least one non-stop-word term with
  the query; a query of only stop words returns no hits. `method: "fts"` on SQLite returns 409.
- Restricted/confidential chunks never appear without the matching `filters.access_levels`.

## 5. Actual execution results

Environment: Linux cloud container, CPU inference, Python 3.13, PostgreSQL 16 + pgvector in
Docker, index `structure-200-40` (204 chunks). Latency is per query after warm-up and includes
every stage (query embedding, SQL, BM25, fusion, cross-encoder, hydration).

### Method comparison on the dev split (40 answerable of 45 questions)

| Method | Hit@5 | Recall@5 | Precision@5 | MRR@10 | nDCG@5 | Recall@1 | Mean ms | p95 ms | Leaks |
|---|---|---|---|---|---|---|---|---|---|
| semantic (Phase 2) | 0.975 | 0.852 | 0.285 | 0.859 | 0.805 | 0.542 | 21.6 | 31.9 | 0 |
| BM25 | 0.925 | 0.769 | 0.240 | 0.803 | 0.728 | 0.533 | 9.1 | 10.8 | 0 |
| PostgreSQL FTS | 0.825 | 0.694 | 0.220 | 0.632 | 0.580 | 0.350 | 9.8 | 13.3 | 0 |
| hybrid (semantic + BM25, RRF) | 1.000 | 0.890 | 0.290 | 0.863 | 0.809 | 0.554 | 26.8 | 31.8 | 0 |
| hybrid (semantic + FTS, RRF) | 0.975 | 0.844 | 0.270 | 0.805 | 0.757 | 0.492 | 30.0 | 38.4 | 0 |
| semantic + rerank | 1.000 | 0.908 | 0.305 | 0.901 | 0.854 | 0.569 | 193.5 | 302.3 | 0 |
| BM25 + rerank | 0.950 | 0.831 | 0.270 | 0.881 | 0.808 | 0.569 | 150.1 | 285.3 | 0 |
| **hybrid + rerank** (chosen) | **1.000** | **0.908** | **0.305** | **0.901** | **0.855** | **0.569** | 201.2 | 309.5 | 0 |
| hybrid (FTS) + rerank | 0.975 | 0.896 | 0.305 | 0.900 | 0.847 | 0.569 | 217.1 | 321.5 | 0 |

RRF k = 60, 10 candidates per retriever, rerank depth 20. The tuning sweep (RRF k 10/60,
candidates 10/30, depth 10/20/30/50, all on dev) is in `reports/retrieval/hybrid_dev_tuning.md`.

nDCG@5 by question category (dev):

| Category (n) | semantic | BM25 | hybrid | semantic + rerank | hybrid + rerank |
|---|---|---|---|---|---|
| exact_fact (10) | 0.804 | 0.823 | 0.866 | 0.938 | 0.938 |
| paraphrase (10) | **0.886** | 0.592 | 0.757 | 0.833 | 0.811 |
| multi_section (7) | 0.782 | 0.624 | 0.805 | 0.835 | 0.839 |
| versioning (6) | 0.898 | 1.000 | 0.917 | 0.939 | 0.939 |
| ambiguous (4) | 0.452 | 0.495 | 0.500 | 0.590 | 0.641 |
| restricted (3) | 0.877 | 0.877 | 1.000 | 0.877 | 0.877 |

What the numbers say:

1. **Reranking is the big win**: +0.05 nDCG@5 and +0.04 MRR over the retriever it reranks,
   for about +270 ms p95 on CPU.
2. **Hybrid alone barely beats semantic overall** (0.809 vs 0.805 nDCG@5). It helps where
   exact terms matter (exact_fact +0.06, versioning, restricted) and **hurts paraphrases**
   (−0.13), where BM25 has no matching words to work with. Averaged, the effects cancel.
3. **Hybrid + rerank ties semantic + rerank** on dev (0.855 vs 0.854; one question moves
   nDCG by about 0.025). Hybrid + rerank was chosen because the keyword side guarantees exact
   identifier matches enter the candidate pool; that is a design argument, not something
   this dev set proves (D-023).
4. **PostgreSQL FTS is much weaker than BM25** (0.580 vs 0.728): `ts_rank_cd` has no IDF, so
   rare, informative terms count the same as common ones.
5. Phase 2's two failure cases are fixed: D02 ("P1 first response time") went from first
   relevant at rank 7 (semantic) to rank 1 (BM25, both reranked pipelines); D31 from rank 5
   to rank 1 with reranking.

### Held-out split (run once, after the configuration was fixed; 13 answerable of 15)

| Method | Hit@5 | Recall@5 | MRR@10 | nDCG@5 | p95 ms | Leaks |
|---|---|---|---|---|---|---|
| semantic | 1.000 | 0.923 | 0.910 | 0.890 | 79.4 | 0 |
| BM25 | 0.923 | 0.923 | 0.885 | 0.895 | 10.1 | 0 |
| hybrid | 1.000 | 0.962 | 0.910 | 0.914 | 30.6 | 0 |
| semantic + rerank | 1.000 | 0.962 | 1.000 | 0.968 | 389.6 | 0 |
| **hybrid + rerank** (chosen) | 1.000 | 0.962 | 1.000 | 0.968 | 356.1 | 0 |

The held-out set confirms the dev ordering (rerank > hybrid ≥ semantic). With 13 scored
questions these are a sanity check, not precise estimates. The semantic p95 of 79 ms is one
slow query out of 15 (mean 23.8 ms); it was not re-run to "fix" it.

### Abstention signal (for Phase 4)

Cross-encoder top-1 scores separate answerable from unanswerable questions better than cosine
did, but not perfectly. Dev: unanswerable max −2.97, and 5 of 40 answerable questions score
below that (minimum −10.08). Held-out: unanswerable max −10.15, answerable min −8.21. A
reranker threshold can be one input to "I don't know", combined with an LLM grounding check;
it cannot be the only one.

## 6. Tests performed

114 tests pass in total (executed): 106 by default (SQLite, hashing encoder, fake reranker),
plus 3 PostgreSQL integration tests and 5 real-model tests. New tests cover the tokeniser and
stemmer (identifiers, stop words), RRF arithmetic and determinism, BM25 identifier matching,
access filters and empty results, BM25 cache rebuild after re-indexing, hybrid candidate
union and filters, rerank ordering without adding chunks, the new API endpoints and their
validation, **PostgreSQL FTS with the GIN index present and access filtering**, hybrid on
Postgres with both keyword methods, and the real cross-encoder preferring the answering passage.
`alembic check` reports no drift; ruff check and format are clean.

## 7. Known limitations

- Small corpus and evaluation set: differences under about 0.03 are within noise; no
  significance testing.
- The reranker is a general web-search model (MS MARCO). It is not tuned to policy documents,
  and deeper candidate lists (30–50) made it slightly worse on dev.
- Reranking costs about 200 ms mean / 300–400 ms p95 per query on CPU.
- BM25 runs in process memory: rebuilt per API process, fine for thousands of chunks, not
  for millions. IDF is computed over the whole index, a minor statistical side channel (D-021).
- The stemmer is deliberately minimal; FTS uses PostgreSQL's English Snowball stemmer.
- No authentication yet: callers state their access levels (Phase 8).
- Docker: the rebuilt image (built with `PRELOAD_MODEL=false`) served all three search endpoints in the sandbox; the first query took 50 s while both models loaded cold, later ones about 0.2 s. The Dockerfile now also preloads the reranker when `PRELOAD_MODEL=true`, but that build path could not be tested here (model downloads fail inside `docker build` in this sandbox).
- Windows-native runs (PowerShell + Docker Desktop) are not yet verified.

## 8. Concepts learned

Sparse vs dense retrieval, inverted indexes, TF-IDF and BM25 (term saturation, length
normalisation), PostgreSQL tsvector/tsquery/GIN, rank fusion and why score fusion is fragile,
bi-encoder vs cross-encoder, retrieve-then-rerank, latency/quality trade-offs, per-category
error analysis. See INTERVIEW_PREP.md, Phase 3.

## 9. Acceptance criteria status

| # | Criterion | Status |
|---|---|---|
| P3-1 | Keyword search (FTS and BM25) with the same access filters | Met |
| P3-2 | Hybrid retrieval with RRF, configurable k and candidates | Met |
| P3-3 | Cross-encoder reranking with measured latency | Met |
| P3-4 | Comparison of keyword, semantic, hybrid, hybrid + rerank on identical dev questions | Met (9 methods) |
| P3-5 | Configuration fixed on dev, held-out run once | Met |
| P3-6 | 0 access leaks for every method | Met |
| P3-7 | Tests pass, including PostgreSQL FTS integration | Met (114) |

## 10. Next phase: Phase 4 (RAG)

Grounded answer generation on top of `/api/v1/search`: token-budgeted context from the top
chunks, a prompt that requires citations to chunk ids, citation validation, refusal when
evidence is weak (reranker score + grounding check), conversation-free single-turn first.
Needs an LLM provider key kept in `.env` (never in the repo or the frontend), or a local model.
