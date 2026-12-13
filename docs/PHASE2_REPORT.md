# Phase 2 Report: Semantic Retrieval

Date: 2026-12-13 · Status: **complete** (acceptance criteria below)

## 1. Features implemented

- **Retrieval evaluation set v1** (`data/evaluation/retrieval_v1.yaml`), written *before* any
  retrieval code: 60 questions (45 dev, 15 held-out) across 7 categories, labelled at section
  level with graded relevance. Tests verify every label points to a real extracted section and
  that no section is labelled in both splits.
- **Token-aware chunking** (`src/enterprisemind/ingestion/chunker.py`) with three strategies:
  fixed windows, recursive (paragraph → line → sentence → word), and structure-aware (one
  chunk per section, split only if too long, prefixed with "Title > heading path"). Sizes are
  measured with the embedding model's own WordPiece tokenizer.
- **Embeddings** (`src/enterprisemind/embeddings/encoder.py`): `all-MiniLM-L6-v2` (384-d) via
  sentence-transformers, batched, L2-normalised, lazy-loaded, model id from configuration,
  small LRU cache for query embeddings (query text only, never results).
- **pgvector storage** (migration `0002`): `retrieval_indexes` (one row per embedding model +
  chunking config, at most one active, enforced by a partial unique index) and
  `document_chunks` with a `vector` column, page range, covered sections and token counts.
- **Controlled re-indexing**: a new model or chunking config always builds a new index that is
  activated when ready; queries refuse an index built by a different model or dimension.
- **Semantic search** (`src/enterprisemind/retrieval/semantic.py`): exact cosine search with
  pgvector's `<=>` operator, with filters inside the SQL query for access level, department,
  document and lifecycle (superseded versions excluded by default).
- **API**: `POST /api/v1/search/semantic`, `GET /api/v1/search/indexes`,
  `POST /api/v1/documents/{id}/reindex`; uploads are auto-indexed into the active index.
- **Evaluation tooling**: metrics module (Hit@k, Recall@k, Precision@k, MRR, nDCG@k,
  percentiles), evaluation runner with access-leak check, `scripts/build_index.py`,
  `scripts/evaluate_retrieval.py` (JSON + Markdown reports).
- **Parser fix found while labelling**: bold body-size PDF subheadings (e.g. "5.2 Health
  Insurance") were merged into the body; they are now detected as headings (D-014).

## 2. Files created or modified

```
NEW  data/evaluation/retrieval_v1.yaml, configs/retrieval.yaml
NEW  src/enterprisemind/ingestion/chunker.py
NEW  src/enterprisemind/embeddings/{__init__,encoder}.py
NEW  src/enterprisemind/retrieval/{__init__,indexing,semantic}.py
NEW  src/enterprisemind/evaluation/{__init__,dataset,metrics,retrieval_eval}.py
NEW  backend/app/api/search.py, backend/app/schemas/search.py
NEW  migrations/versions/0002_phase2_chunks_embeddings.py
NEW  scripts/build_index.py, scripts/evaluate_retrieval.py
NEW  tests/test_chunker.py, test_metrics.py, test_eval_dataset.py, test_retrieval.py,
     test_api_search.py, test_model_encoder.py
MOD  src/enterprisemind/{config.py, db/models.py, ingestion/parser.py, ingestion/tokens.py,
     ingestion/pipeline.py}, backend/app/{main.py, state.py, api/documents.py,
     schemas/documents.py}, scripts/ingest_corpus.py, tests/{conftest.py, test_parser.py,
     test_corpus.py, test_postgres_integration.py}, requirements.txt, pyproject.toml,
     backend/Dockerfile, docker-compose.yml, .env.example, docs/*, reports/*
```

## 3. Commands (Windows PowerShell)

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt; pip install --no-deps -e .
docker compose up -d db
alembic upgrade head                       # applies 0002
python scripts\ingest_corpus.py            # re-run if you ingested before the parser fix (see below)

# Build the chosen index and make it active (downloads the model, ~90 MB, on first run)
python scripts\build_index.py --name structure-200-40 --strategy structure --size 200 --overlap 40 --activate

# Optional: the other configurations from the comparison
python scripts\build_index.py --name fixed-128-32 --strategy fixed --size 128 --overlap 32
python scripts\build_index.py --name recursive-200-40 --strategy recursive --size 200 --overlap 40

python scripts\evaluate_retrieval.py --split dev
uvicorn app.main:app --app-dir backend --reload

$body = @{ query = "How many annual leave days can I carry forward?"; top_k = 3 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/search/semantic -ContentType "application/json" -Body $body
```

Existing Phase 1 databases: the parser now finds four extra handbook subheadings. To pick them
up, delete and re-ingest the handbook (or start from an empty database), then rebuild the index.

## 4. Expected behaviour

- `build_index.py` prints chunk counts and timings; `/api/v1/search/indexes` lists the index
  as `ready` and `is_active: true`.
- A search returns ranked chunks with cosine score, document, heading path, pages and timings.
  Without `filters.access_levels`, confidential/restricted documents never appear.
- Searching before any index exists returns 409 `index_unavailable`.

## 5. Actual execution results

Environment: Linux cloud container, 4 vCPU, CPU inference, Python 3.13, PostgreSQL 16 +
pgvector in Docker. Corpus v0.1.0 (24 documents, 204 sections). Latency includes query
embedding + SQL search + result hydration, measured per query after a warm-up.

### Chunking comparison on the dev split (40 answerable of 45 questions)

| Index | Chunks | Truncated | Hit@5 | Recall@5 | Precision@5 | MRR@10 | nDCG@5 | Ctx tokens@5 | p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| **structure-200-40** (chosen) | 204 | 0 | 0.975 | 0.852 | 0.285 | 0.859 | **0.805** | 225 | 31.4 |
| structure-200-40, no context | 204 | 0 | 0.975 | 0.854 | 0.285 | 0.735 | 0.726 | 216 | 31.1 |
| recursive-200-40 | 61 | 0 | 0.950 | 0.887 | 0.320 | 0.808 | 0.780 | 736 | 33.0 |
| fixed-128-32 | 92 | 0 | 0.950 | 0.860 | 0.420 | 0.761 | 0.726 | 565 | 32.5 |
| fixed-256-50 | 46 | 23 | 0.950 | 0.867 | 0.325 | 0.815 | 0.765 | 1,015 | 31.4 |
| fixed-512-64 | 26 | 19 | 0.950 | 0.844 | 0.250 | 0.890 | 0.786 | 1,669 | 39.0 |

Why structure-200-40 was chosen: highest nDCG@5, and it delivers the relevant text in about
225 tokens per query versus 565–1,669 for the other strategies, which matters for the
Phase 4 prompt budget. Large chunks look good on recall and MRR here because labels are per
section: a chunk holding a whole document "contains" the labelled section, but it carries
7× more text, and over half of fixed-256/512 chunks exceed the model's 254-token input and
were silently truncated.

**Ablation:** removing the "Title > heading path" context line lowered MRR@10 from 0.859 to
0.735 and nDCG@5 from 0.805 to 0.726 with the same chunks.

### Held-out split (run once, chosen config only; 13 answerable of 15 questions)

| Index | Hit@5 | Recall@5 | MRR@10 | nDCG@5 | p95 ms | Access leaks |
|---|---|---|---|---|---|---|
| structure-200-40 | 1.000 | 0.923 | 0.910 | 0.890 | 29.8 | 0 |

With only 13 scored questions, one question changes MRR by about 0.04–0.08, so the held-out
numbers are a sanity check, not a precise estimate.

### Other measurements

- Index build for 24 documents: 2.4 s (chunking + embedding + insert) on CPU.
- Access control: 0 of 60 questions returned a confidential/restricted chunk under employee
  access, for every index (filter applied in SQL before ranking).
- Unanswerable questions: top-1 cosine scores overlap with answerable ones on dev (highest
  unanswerable score 0.514; lowest answerable 0.289), so **a similarity threshold alone cannot
  decide when to abstain**. Phase 3 reranker scores and Phase 4 LLM grounding checks are needed.

### Where semantic search fails (dev, chosen config)

- D02 "first response time for a P1 incident": the answer sits in a table row ("P1 Critical |
  15 minutes"); the incident runbook ranks higher and the correct section is first at rank 7.
  Exact identifiers like "P1" are what keyword search (Phase 3) is for.
- D31 "When can new employees use annual leave?": the handbook's general leave section ranks
  above the precise "2.3 Employees on Probation" section (rank 5).
- Ambiguous questions ("What is the limit?") retrieve plausible but arbitrary sections, as
  expected; Phase 4 should ask a clarifying question.

## 6. Tests performed

99 tests passing in total: 93 run by default (SQLite, deterministic hashing encoder), plus
2 PostgreSQL + pgvector integration tests (`-m integration`) and 4 real-model tests
(`EM_RUN_MODEL_TESTS=1`), all executed. New tests cover chunk size limits, overlap, coverage
and section boundaries; hand-computed metric values; dataset integrity and leakage; index
lifecycle, reindex idempotency, encoder/index compatibility, single active index; access,
department, document and lifecycle filters; API search, auto-indexing and reindexing; and
**pgvector search returning exactly the same ranking and scores as brute-force numpy**.

## 7. Known limitations

- Small corpus (204 sections) and small evaluation set; metric differences of a few
  hundredths between configs are within noise. No significance testing yet.
- Section-level labels favour large chunks on recall/MRR (reported alongside precision and
  context tokens to make this visible).
- No authentication yet: the caller passes its access levels (Phase 8 derives them from the user).
- Exact search only; at this size it needs no index. HNSW will be benchmarked when the corpus grows.
- English-only model; 256-token input limit.
- Docker: the API image built and ran in the Linux sandbox with `--build-arg PRELOAD_MODEL=false` (model copied into the cache volume); semantic search answered through the container. The default build, which downloads the model during `docker build`, failed in the sandbox because of its network restrictions and is untested on a normal network. If it fails for you, build with `PRELOAD_MODEL=false` and the model downloads on first query.
- Windows-native runs (PowerShell + Docker Desktop) are not yet verified.

## 8. Concepts learned

Embeddings, bi-encoders, mean pooling, normalisation, cosine vs dot product vs Euclidean,
WordPiece tokenisation and input limits, chunking trade-offs, contextual chunk headers,
exact vs approximate nearest-neighbour search, ranking metrics, evaluation leakage,
dev/held-out discipline. See INTERVIEW_PREP.md, Phase 2.

## 9. Acceptance criteria status

| # | Criterion | Status |
|---|---|---|
| P2-1 | ≥50 reviewed evaluation questions with dev/held-out split, created before tuning | Met (60: 45 + 15) |
| P2-2 | Token-aware chunking with ≥2 strategies, configurable size/overlap, model tokenizer | Met (3 strategies) |
| P2-3 | Sentence-Transformer embeddings with model id + dimension tracked | Met |
| P2-4 | pgvector storage via migration; controlled re-indexing; no mixed embeddings | Met |
| P2-5 | Semantic search API with metadata and access filters | Met |
| P2-6 | Measured Recall@5, Hit@5, MRR, nDCG@5, mean/p95 latency | Met |
| P2-7 | Chunk-size/strategy comparison | Met (6 configs) |
| P2-8 | Tests pass, including Postgres integration | Met (99) |

## 10. Next phase: Phase 3 (hybrid retrieval and reranking)

PostgreSQL full-text search (tsvector + GIN) and a BM25 baseline; Reciprocal Rank Fusion;
cross-encoder reranking (`cross-encoder/ms-marco-MiniLM-L-6-v2`, 20 → 5) with its added
latency; one comparison table for keyword / semantic / hybrid / hybrid + rerank on the same
dev questions, then one held-out run.
