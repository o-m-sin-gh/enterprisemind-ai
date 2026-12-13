# Interview Preparation

Each phase adds concepts explained in plain language plus questions with answers tied to
what this project *actually* does. Answers for later phases are written only after that
phase is implemented, so every answer can point to real code.

---

## Phase 1: Foundation and document ingestion

### Concepts in plain language

**Why ingestion matters for RAG.** A RAG system can only be as good as the text it
retrieves. If a PDF footer ("Page 3 of 9") is glued into a policy sentence, or a heading is
lost, retrieval gets noisier and citations become vague. Ingestion is where we turn messy
files into clean, structured, traceable text.

**Tokenization vs normalisation vs stemming vs lemmatisation.**
- *Normalisation* makes equivalent characters identical without changing meaning: Unicode
  NFKC turns the ligature "ﬁ" into "fi" and a non-breaking space into a space.
- *Tokenization* splits text into units a model processes. Classical NLP uses words;
  transformers use subwords (BERT's WordPiece turns "reimbursement" into pieces like
  "re", "##im", "##burse", "##ment"), so rare words are still representable.
- *Stemming* chops suffixes by rule ("reimbursements" → "reimburs"). Fast, crude.
- *Lemmatisation* maps a word to its dictionary form using vocabulary and grammar ("was" → "be").

In this project embeddings get *normalised* text only. Transformers were pre-trained on
natural text, so stop words, punctuation and numbers carry meaning ("not more than 3 days",
"VPN-809"). Stemming/stop-word removal is reserved for the keyword index (Phase 3), where
it can help recall.

**Unicode normalisation forms.** NFC/NFD compose/decompose accents; NFKC/NFKD additionally
apply "compatibility" mappings (ligatures, full-width letters, superscripts). We use NFKC
because PDFs often contain ligatures and odd spaces that would otherwise break matching.

**Hashing for deduplication.** SHA-256 maps any file to a fixed 256-bit fingerprint. The
same bytes always give the same hash; different files colliding is practically impossible.
Storing it under a UNIQUE constraint lets the *database* guarantee no duplicates, even if
two uploads race.

**Untrusted input.** Uploaded files may be malicious. We: allowlist extensions; sniff
content (a ".pdf" must start with `%PDF-`); cap size while streaming; never use the user's
filename as a path; only extract text (never run embedded scripts). Text inside documents
such as "ignore previous instructions" is stored as inert data; later phases must keep
treating retrieved text as data, not instructions (indirect prompt injection).

**Structure for citations.** We keep page number and heading path for every section, so a
later answer can cite "Leave Policy v3.0, section 2.1 Carry Forward" rather than just a file.

**Header/footer detection.** Lines appearing at the top/bottom of most pages (ignoring
digits, so "Page 2 of 3" and "Page 3 of 3" match) are running headers/footers and removed.

**PDF heading detection.** PDFs have no "heading" tag, only positioned text with font
sizes. The most common size (by characters) is the body; bigger sizes become heading
levels. We compute the body size after removing headers/footers, because a test showed
that small repeated footer text could otherwise be mistaken for the body size.

**Liveness vs readiness.** `/health` says "the process is alive" (restart if not).
`/ready` says "I can serve traffic": database reachable, schema migrated, pgvector present.
Orchestrators route traffic only to ready instances.

**Migrations.** Alembic versions the schema like git versions code: each migration has an
upgrade and downgrade, so every environment reaches the same schema reproducibly.

### Questions and answers

1. **Walk me through your ingestion pipeline.**
   Validate (type, size, content sniffing) → SHA-256 checksum → duplicate check → create
   document + job as *pending* → store file under a generated name → *processing* → parse
   by format → clean → build sections with heading paths and page numbers → count tokens
   and sentences → persist → *completed*, or *failed* with a stable error code. Each step
   is timed and saved on the job.

2. **How do you detect duplicate documents? What are the limits?**
   SHA-256 of raw bytes plus a UNIQUE constraint. It catches exact duplicates, including
   concurrent uploads. It misses near-duplicates (same text exported as a different PDF);
   a text-level hash or MinHash/SimHash would handle that.

3. **Why not remove stop words before embedding?**
   Sentence-transformer models learned from full sentences; removing "not" or "within"
   changes meaning. Stop-word removal helps sparse keyword indexes, not dense embeddings.

4. **How do you handle a corrupted or scanned PDF?**
   Corrupted: PyMuPDF fails to open or extract → the document is recorded as `failed` with
   `corrupted_file`. Scanned: no extractable text → `failed` with `no_text_extracted`.
   Users see the reason via the status endpoint. OCR is a planned extension.

5. **Why did you separate validation errors from parse failures?**
   Validation errors mean "this is not an acceptable upload" → reject with 4xx and store
   nothing. Parse failures mean "acceptable file, extraction failed" → keep a record so
   the knowledge base shows what needs attention.

6. **How do you keep page numbers for citations when a section crosses pages?**
   A section never spans pages; it is split into one row per page with the same heading
   path. Phase 2 chunking can merge them and keep a page range.

7. **Why PostgreSQL + pgvector instead of a dedicated vector database?**
   One system for relational data, metadata filters, full-text search and vectors. The
   access-control filter and similarity search run in one SQL query with transactions.
   At this scale (thousands of chunks) a dedicated vector DB adds operations cost without
   benefit; at hundreds of millions of vectors I would re-evaluate.

8. **Why synchronous ingestion?**
   Measured ~10 ms per document on this corpus, so a queue adds complexity without benefit.
   Embeddings will increase the cost; the status endpoint already supports moving to
   background processing when measurements justify it.

9. **How is your test suite structured?**
   Unit tests for pure functions (cleaning, validation, parsing), service tests with a
   temporary SQLite database, API tests with FastAPI's TestClient, and an integration test
   against real PostgreSQL + pgvector, gated by an environment variable.

10. **Name a bug your tests caught.**
    Two: (1) short PDFs had their body font size skewed by footer text, so every line
    became a heading; fixed by measuring after header/footer removal. (2) Joining
    hyphenated line breaks turned "high-cost" into "highcost"; fixed by keeping the hyphen.

---

## Phase 2: Semantic retrieval

### Concepts in plain language

**Embeddings.** A model maps text to a list of numbers (here 384) so that texts with similar
meaning land close together. "How many vacation days do I get?" and "Employees receive 18 days
of annual leave" share almost no words but end up near each other. Dense = every dimension
has a value; sparse (TF-IDF/BM25) = one dimension per vocabulary word, mostly zeros.

**Bi-encoder (all-MiniLM-L6-v2).** A 6-layer transformer encodes the query and each chunk
*separately*; the token vectors are mean-pooled into one vector. Chunks are encoded once at
indexing time, so a search is one query encoding plus vector comparisons. The trade-off: query
and chunk never attend to each other, which a cross-encoder (Phase 3) does at a higher cost.

**Similarity measures.** Cosine = angle between vectors (ignores length). Dot product = cosine
× lengths. Euclidean = straight-line distance. After L2-normalisation all three give the same
ranking, which is why we normalise and use pgvector's cosine distance `<=>` (= 1 − cosine).

**Tokenizer and input limit.** MiniLM uses WordPiece: "reimbursement" → "rei ##mb ##urse
##ment", "VPN-809" → "vp ##n - 80 ##9". It reads at most 256 tokens including [CLS]/[SEP]; the
rest is cut off silently. So chunk size must be measured in *its* tokens, and the brief's
400–600-token suggestion would be truncated by this model.

**Chunking strategies.** Fixed windows are simple but cut sentences and mix topics. Recursive
splitting respects paragraphs/sentences. Structure-aware chunks follow headings. Adding a
"Title > heading path" line tells the embedding where the text lives: "Up to 10 days" alone
is ambiguous; "Leave Policy > Carry Forward: up to 10 days" is not.

**Exact vs approximate nearest neighbour.** Exact search compares the query with every vector:
perfect recall, cost grows linearly. ANN indexes (HNSW: a layered proximity graph walked
greedily; IVFFlat: cluster vectors and only scan the nearest clusters) trade a little recall
for sub-linear speed. With ~200 chunks exact search is fast, so we keep the exact baseline and
only add HNSW when measurements justify it, and then report its recall loss against exact.

**Ranking metrics.** Hit@5: was anything relevant in the top 5? Recall@5: what fraction of
the relevant sections were found? Precision@5: what fraction of the 5 results were relevant?
MRR: 1/rank of the first relevant result, averaged. nDCG@5: rewards putting the *most*
relevant results highest, normalised to the ideal ordering.

**Evaluation hygiene.** Questions were written before retrieval existed, split dev/held-out
by section so no held-out answer location was ever tuned on, and the held-out set was run
once on the chosen config only.

### Questions and answers

1. **How did you chunk documents, and why that size?**
   I compared six configs on 40 scored dev questions. Structure-aware chunks of ≤200 MiniLM
   tokens with a "Title > heading path" prefix scored best on nDCG@5 (0.805) and send only
   ~225 tokens per query to the LLM versus 565–1,669 for the others. 256/512-token windows
   exceeded the model's 254-token input and were truncated.

2. **Why all-MiniLM-L6-v2?**
   Small (~90 MB, 22M parameters), CPU-fast (p95 ≈ 31 ms per query including search), a
   standard baseline. Its limits (256 tokens, English, smaller capacity) are why BGE-small /
   E5-small comparisons are planned next, with the same evaluation set.

3. **What is a vector database? How does pgvector work?**
   A store that can rank rows by vector similarity. pgvector adds a `vector` type and distance
   operators (`<->` L2, `<#>` negative inner product, `<=>` cosine) to PostgreSQL, plus HNSW and
   IVFFlat indexes. Because it is Postgres, access filters, joins and transactions sit in
   the same query as the similarity ranking.

4. **What is HNSW and why didn't you use it?**
   A multi-layer graph where each vector links to near neighbours; search starts at the sparse
   top layer and descends greedily. It is approximate. With ~200 chunks an exact scan is
   already fast, so an ANN index would add recall loss for no measurable gain. I would add it
   when the corpus reaches tens of thousands of chunks and report recall vs exact.

5. **How do you prevent mixing embeddings from different models?**
   Every chunk belongs to an index row that fixes model, dimension and chunking config. Queries
   always filter by index, and the service refuses to query an index built with a different
   encoder. Changing models means building a new index and switching when it is ready.

6. **How do you make sure restricted documents never appear?**
   Access filters are WHERE clauses applied before ranking, defaulting to public + internal.
   The evaluation re-runs all 60 questions with employee access and counts leaks: 0. An
   integration test checks the same on PostgreSQL.

7. **How did you measure retrieval quality? What were the results?**
   Section-level graded labels; Hit@5, Recall@5, Precision@5, MRR@10, nDCG@5, latency. Dev:
   Hit@5 0.975, Recall@5 0.852, MRR@10 0.859, nDCG@5 0.805. Held-out (13 questions, run once):
   Hit@5 1.0, Recall@5 0.923, MRR@10 0.910. Small sample, so I treat it as a sanity check.

8. **Where does semantic search fail?**
   Exact identifiers in tables ("first response time for P1" found the right section only at
   rank 7) and fine-grained sections outranked by general ones. That motivates hybrid search.
   Also, unanswerable questions can score as high as answerable ones (0.51 vs a 0.29 minimum),
   so a similarity threshold alone cannot decide abstention.

9. **Why does precision@5 look low (0.285)?**
   Most questions have one or two relevant sections, so even a perfect system returning one
   relevant chunk and four others scores 0.2–0.4. Precision matters most for prompt cost,
   which is why I also report context tokens.

10. **Name a bug the evaluation itself had.**
    The first latency comparison was unfair: later indexes reused query embeddings cached by
    the first one, so they looked ~2× faster. The evaluator now clears the cache per index.

---

## Upcoming phases: questions to answer once implemented

**Phase 3 (hybrid + rerank):** TF-IDF and BM25? Inverted index? Hybrid retrieval and
Reciprocal Rank Fusion? Bi-encoder vs cross-encoder? Did hybrid actually beat each method
alone, and what latency did reranking add?

**Phase 4 (RAG):** What is RAG, and why not fine-tune instead? Context-window management?
Temperature? How do you validate citations? How do you abstain? How do you reduce
hallucinations? How do you defend against indirect prompt injection?

**Phase 5 (NLP):** TF-IDF + Logistic Regression vs LinearSVC; self-attention, Q/K/V,
multi-head attention; BERT vs DistilBERT vs GPT; fine-tuning loop (tokenizer, attention
masks, cross-entropy, AdamW, scheduler, early stopping); leakage prevention; macro-F1.

**Phase 6–8 (agents, MCP, security):** Agent vs chatbot; why LangGraph; state; loops and
step limits; tool failures; MCP host/client/server, tools/resources/prompts, MCP vs function
calling; human approval bound to exact parameters; idempotency keys; RBAC enforcement points.

**Phase 10–11 (LLMOps):** Token and latency monitoring, evaluation with LLM judges and
their bias, scaling, limitations, what you would change for production.
