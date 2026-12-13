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

## Upcoming phases: questions to answer once implemented

**Phase 2–3 (retrieval):** What are embeddings? Dense vs sparse? Cosine vs dot product vs
Euclidean, and why normalise? Bi-encoder vs cross-encoder? How did you chunk and why that
size? How does pgvector search? Exact vs approximate (HNSW, IVFFlat)? TF-IDF and BM25?
Inverted index? Hybrid retrieval and Reciprocal Rank Fusion? How did you measure Recall@K,
MRR, nDCG? Did hybrid actually beat each method alone?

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
