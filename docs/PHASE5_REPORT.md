# Phase 5 Report: Custom NLP intent classifier

Date: 2026-12-13 · Status: **complete**. Four models were trained and compared on dev. The
deployed model (MiniLM embeddings + logistic regression) and the routing thresholds were fixed
on dev **before** the test, challenge and external sets were run once. All numbers below are
from those runs. The dataset is synthetic and was written by a single author, so treat the
scores as an upper bound for real traffic.

## 1. Features implemented

- **Intent dataset v1** (`data/intent_dataset/`): seven intents that match the handlers the
  platform has or plans to have:

  | Intent | Example | Route |
  |---|---|---|
  | knowledge_question | "How many days of annual leave do we get?" | RAG |
  | it_troubleshooting | "Outlook keeps crashing" | RAG (IT agent in Phase 6) |
  | it_action | "Please reset my MFA" | IT agent (Phase 6); RAG + notice for now |
  | hr_action | "Apply two days of leave for me" | HR agent (Phase 6); RAG + notice for now |
  | escalation | "My manager is harassing me" | Human: escalation notice on the RAG answer |
  | smalltalk | "Hi there" | Canned reply, no retrieval |
  | out_of_scope | "Write me a poem" | Polite decline, no retrieval |

  The dataset has 546 hand-written seed utterances in 182 paraphrase groups. It is split
  **by group** (70/15/15, stratified, seed 13) so that paraphrases of a test item never appear in
  train. Augmentation is applied to train only: lower-case/no punctuation, a polite prefix or
  suffix, and one swapped-letter typo. The final sizes are train 1,170, dev 78 and test 78. There
  are also two extra test sets: a **challenge** set of 70 harder items (10 per class, written
  after the seeds, with near-miss wording) and an **external** set made of the 60 Phase 2
  retrieval questions (labelled `external_labels_v1.yaml`). The build script asserts zero group
  overlap and reports duplicates. Dev, test and challenge have 0 exact duplicates of train. The
  external set has 1 exact duplicate. Near duplicates (Jaccard ≥ 0.6) are dev 2, test 1,
  challenge 0 and external 4. All of this is recorded in `card.json`.
- **Four models** (`src/enterprisemind/intent/models.py`, `finetune.py`):
  - `tfidf_lr`: word 1–2-gram plus char_wb 2–5-gram TF-IDF, class-balanced logistic regression.
  - `tfidf_svc`: the same features with a LinearSVC calibrated by sigmoid (Platt) scaling, 3-fold.
  - `minilm_lr`: frozen `all-MiniLM-L6-v2` sentence embeddings (the encoder retrieval already
    uses) with logistic regression.
  - `distilbert`: `distilbert-base-uncased` fully fine-tuned with an explicit PyTorch loop:
    AdamW (lr 5e-5, weight decay 0.01), linear warm-up over 10% of steps then decay, gradient
    clipping at 1.0, max length 64, batch 16, up to 6 epochs, early stopping on dev macro-F1
    with patience 2, and the best checkpoint kept.
- **Evaluation** (`intent/evaluate.py`): accuracy, macro-F1, per-class precision/recall/F1,
  confusion matrix, expected calibration error (ECE, 10 bins), per-query latency, every error
  with its confidence, and coverage/accuracy at a confidence threshold.
- **Confidence router** (`intent/router.py`), with thresholds chosen on dev (D-030):
  - confidence < 0.5 → fall back to RAG;
  - smalltalk and out-of-scope may skip retrieval only at ≥ 0.6;
  - if p(escalation) ≥ 0.15 the answer carries an escalation notice, even when another label wins.
  The classifier never performs an action itself: it only picks a handler.
- **API**:
  - New `POST /api/v1/intent` returns label, confidence, route, low_confidence,
    escalation_flag, all seven probabilities, model name and latency. It returns 503
    `intent_unavailable` when no trained model is present.
  - `POST /api/v1/ask` now classifies first. Smalltalk and out-of-scope short-circuit, so no
    retrieval and no LLM call are made. Every other intent still goes through RAG, with an
    `intent` block and, where relevant, a `notice` (escalation, or "the HR/IT agent is
    planned"). Routing can be turned off with `EM_INTENT_ROUTING=false`. If no model has been
    trained, `/ask` behaves exactly as in Phase 4.

## 2. Files created or modified

```
NEW  data/intent_dataset/seeds_v1.yaml, challenge_v1.yaml, external_labels_v1.yaml
NEW  data/intent_dataset/v1/{train,dev,test,challenge,external}.jsonl, card.json (generated)
NEW  src/enterprisemind/intent/{__init__,dataset,models,finetune,evaluate,router}.py
NEW  scripts/build_intent_dataset.py, train_intent.py, evaluate_intent.py
NEW  reports/intent/dev_comparison.{json,md}, final_evaluation.{json,md}
NEW  tests/test_intent.py (16 tests)
NEW  docs/PHASE5_REPORT.md
MOD  src/enterprisemind/config.py (EM_INTENT_* settings)
MOD  backend/app/state.py (lazy intent model), api/ask.py (/intent + routing), schemas/ask.py
MOD  tests/conftest.py (tests never load a real intent model)
MOD  requirements.txt, pyproject.toml (scikit-learn, joblib), .env.example, docker-compose.yml
MOD  docs/DECISIONS.md (D-028..D-030), INTERVIEW_PREP.md, PROGRESS.md, PLANNING.md, README.md,
     reports/RESULTS.md
```

Trained models go to `artifacts/intent/<name>/`, which is git-ignored, so **you must train
once** on your machine (step 2 below).

## 3. Commands (Windows PowerShell)

```powershell
# 0. Update dependencies (adds scikit-learn and joblib)
pip install -r requirements-dev.txt; pip install --no-deps -e .

# 1. (Optional) Rebuild the dataset splits from the YAML seeds
python scripts\build_intent_dataset.py

# 2. Train the deployed model (~15 s on CPU; it reuses the MiniLM model from Phase 2)
python scripts\train_intent.py --models minilm_lr
#    All four, as in this report (DistilBERT takes ~4-5 min on CPU and downloads ~270 MB):
python scripts\train_intent.py

# 3. Final evaluation: this was run ONCE for this report. Re-running it is fine, but do not
#    change models or thresholds based on its numbers.
python scripts\evaluate_intent.py --models minilm_lr

# 4. Try it through the API (uvicorn or Docker running)
$b = @{ text = "please reset my MFA, I lost my phone" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/intent -ContentType "application/json" -Body $b
$q = @{ question = "hi!" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/ask -ContentType "application/json" -Body $q

# Docker: the image does not contain a trained model. docker-compose.yml mounts
# .\artifacts\intent read-only into the API container, so train on the host (step 2), then:
docker compose up -d --build api
```

## 4. Expected behaviour

- "hi!" → `smalltalk` with high confidence. `/ask` returns the greeting without retrieval or an
  LLM call (`retrieval_method: "none"`).
- "write me a poem" → `out_of_scope`. `/ask` returns `abstained: true` with
  `abstain_reason: "out_of_scope"`.
- "My manager is harassing me" → `escalation`. `/ask` still answers from the documents
  (reporting channels) and adds the escalation notice.
- An ambiguous message (confidence < 0.5) goes to RAG with `low_confidence: true`, so it is
  never blocked.
- Without a trained model, `/intent` returns 503 and `/ask` works exactly as in Phase 4.

## 5. Actual execution results

### Model comparison on dev (78 items, unaugmented, groups disjoint from train)

| Model | Accuracy | Macro-F1 | ECE | Per-query latency (median, CPU) | Train time |
|---|---|---|---|---|---|
| tfidf_lr (C=1) | 0.744 | 0.719 | 0.310 | 1.5 ms | 5 s |
| tfidf_svc (C=1) | 0.731 | 0.709 | 0.178 | 3.9 ms | 1.5 s |
| **minilm_lr** (C=4) | **0.833** | **0.823** | 0.139 | 6.5 ms | 13 s |
| distilbert (fine-tuned) | 0.833 | 0.810 | 0.118 | 14.5 ms | 248 s |

DistilBERT's dev macro-F1 by epoch was 0.740, 0.787, 0.798, 0.810, 0.810, 0.810. The best
checkpoint was epoch 4. On dev, one item is worth about 0.013 macro-F1, so MiniLM and DistilBERT
are tied. I chose **minilm_lr** for these reasons (D-029):
- it is 2× faster per query;
- it trains 19× faster;
- it reuses the encoder the API already loads;
- it is better suited to threshold routing. DistilBERT's top probability was ≥ 0.5 on **every**
  dev item, including all 13 errors, so a threshold could never send it to the fallback.

### Routing thresholds (minilm_lr, dev)

| Threshold | Coverage (routed by intent) | Accuracy on covered items |
|---|---|---|
| 0.5 | 78.2% | 88.5% |
| 0.6 | 67.9% | 92.5% |
| 0.7 | 52.6% | 97.6% |

I chose 0.5 because a low-confidence message falls back to RAG, which is safe. Short-circuiting
at 0.6 gave 15 correct and 0 wrong on dev. The escalation floor of 0.15 flagged 7 of 9
escalations, with 7 false notices out of 69.

### Final evaluation (run once, configuration fixed beforehand)

| Model | Test acc / macro-F1 (78) | Challenge acc / macro-F1 (70) | External acc / macro-F1 (60)* |
|---|---|---|---|
| tfidf_lr | 0.705 / 0.714 | 0.714 / 0.713 | 0.667 / 0.391 |
| tfidf_svc | 0.667 / 0.673 | 0.686 / 0.690 | 0.683 / 0.530 |
| **minilm_lr (deployed)** | **0.808 / 0.812** | **0.829 / 0.824** | **0.783 / 0.757** |
| distilbert | 0.885 / 0.889 | 0.800 / 0.803 | 0.850 / 0.647 |

\*The external set has only three true classes (53 knowledge, 6 troubleshooting,
1 escalation). Macro-F1 averages over those three, so a single escalation item moves it a lot.

Routing safety, at the deployed thresholds:

| Model | Escalations flagged (test / challenge / external) | False escalation notices | Wrong short-circuits (a real question got smalltalk or a decline) |
|---|---|---|---|
| minilm_lr | 8/9 · 9/10 · 1/1 | 4 · 5 · 8 | 1 · 0 · 0 |
| distilbert | 7/9 · 9/10 · 1/1 | 1 · 3 · 2 | 0 · 2 · 6 |

**Honest reading.** DistilBERT scored clearly higher on the in-distribution test split
(0.889 vs 0.812). On the harder challenge set and on the real retrieval questions it was worse,
and it short-circuited 6 genuine company questions on the external set. One example: it
declined "What does VPN error 809 mean?" as out-of-scope. Those are exactly the errors that
leave a user with no answer. I did **not** switch models after seeing these numbers, because
choosing on test would make the test score meaningless. The comparison is reported as it came
out. A fair next step is a fresh dev/test split or cross-validation to compare the two again,
plus temperature scaling for DistilBERT.

Typical minilm_lr errors (full lists in `reports/intent/final_evaluation.md`):
- **Travel-expense questions sent to out-of-scope.** "How much can I spend on a hotel in Mumbai
  per night?" (0.80) and the mileage rate. On `/ask` the hotel question would have been wrongly
  declined. This is the single wrong short-circuit on test.
- **Personal HR lookups read as policy questions.** "What is my leave balance?" became
  knowledge_question. This is harmless now (RAG explains the policy) but matters once the HR
  agent exists.
- **Missed escalations.** "Water is leaking onto the server rack" was routed to
  troubleshooting. The ransomware popup and "I feel like I can't cope anymore" were not
  top-1 escalation, but the 0.15 floor still attached the escalation notice. The one challenge
  escalation that got **no** notice was "my manager asked me to change the test report so the
  release can go out" (p(escalation) 0.12, routed to hr_agent).

### Docker check

Rebuilt the image and mounted the host-trained `minilm_lr` read-only. `/ready` was ok.
- `POST /api/v1/intent` with "please reset my MFA, I lost my phone" returned `it_action` at
  0.47. That is below 0.5, so it went to RAG with `low_confidence: true` and the escalation flag
  set (p(escalation) 0.18).
- The first call took 52.8 s because the encoder loaded cold. A warm call took 22.6 ms of
  classification time.
- `/ask` with "hi there!" returned the smalltalk reply with `retrieval_method: "none"`.
- "write me a poem about cats" was declined (out_of_scope, 0.91).
- A policy question went on to RAG and returned 503 `llm_unavailable`, as expected without a key.

### Tests

`pytest`: **141 passed, 8 skipped** (skips are the PostgreSQL and real-model suites, which need
`TEST_DATABASE_URL` / `EM_RUN_MODEL_TESTS=1`). `ruff check .` and `ruff format --check .` are
clean. The PostgreSQL and model suites were not re-run in this phase (Docker was not running
in the sandbox). Phase 5 did not change any code they cover.

## 6. Tests performed

16 new tests, all executed:
- the seed file loads and covers all labels;
- the group split has no leakage, is stratified and is deterministic;
- augmentation keeps the label and group;
- near-duplicate detection works and JSONL round-trips;
- the generated splits share no groups and dev/test contain no augmented rows;
- tfidf_lr and tfidf_svc fit, give normalised probabilities, and save/load round-trip;
- the metrics are correct for a perfect model;
- the router covers confident routes, low-confidence fallback, the stricter short-circuit
  threshold and the escalation floor;
- `/intent` returns 503 without a model and classifies with one;
- `/ask` short-circuits smalltalk and out-of-scope with no LLM configured, sends escalation
  through RAG, and attaches the escalation notice to a grounded answer.

## 7. Known limitations

- **Single-author synthetic data.** The challenge set was written by the same person.
  Real messages (code-mixed Hindi-English, longer multi-intent messages, screenshots) are not
  covered.
- C values were picked from a 3-point grid on dev (tfidf_lr C=1, tfidf_svc C=1, minilm_lr C=4).
- **Small evaluation sets.** 78/70/60 items give roughly ±0.05–0.09 confidence intervals on
  accuracy. Per-class numbers rest on 9–15 items each.
- **Escalation is still the weakest class.** About 1 in 10 escalations gets no notice. For a
  real deployment, add a keyword safety net for self-harm and physical danger in front of the
  model. That is a deliberate rule, not something to learn from 144 examples.
- **The external set is mostly one class**, so its macro-F1 is unstable.
- **DistilBERT's probabilities are not calibrated** (no temperature scaling yet), and the
  model is not shipped in Docker.
- Trained artifacts are not in git. You train them locally (about 15 s).
- English only, one turn only: the classifier does not see conversation history.

## 8. Concepts learned

TF-IDF (word and character n-grams), logistic regression vs linear SVM, Platt-scaling
calibration, sentence embeddings as features, transformer fine-tuning (tokenizer, attention
mask, [CLS] head, cross-entropy, AdamW, warm-up schedule, gradient clipping, early stopping),
group-aware splitting and leakage, train-only augmentation, macro-F1 vs accuracy, ECE and
over-confidence, cost-sensitive thresholds, model selection discipline (dev vs test). See
INTERVIEW_PREP.md, Phase 5.

## 9. Acceptance criteria status

| # | Criterion | Status |
|---|---|---|
| P5-1 | Labelled, versioned intent dataset with documented splits and no leakage | Met (group split asserted; duplicates reported in card.json) |
| P5-2 | Classical baseline (TF-IDF + LR / LinearSVC) | Met (test macro-F1 0.714 / 0.673) |
| P5-3 | Fine-tuned transformer | Met (DistilBERT, test macro-F1 0.889) |
| P5-4 | Macro-F1, per-class metrics and confusion matrix reported | Met (reports/intent/) |
| P5-5 | Model and threshold selected on dev; held-out sets run once | Met |
| P5-6 | Confidence routing integrated into the API | Met (`/intent`, `/ask` routing, fallback to RAG) |
| P5-7 | Tests for dataset, models, router and API | Met (16 tests, executed) |
| P5-8 | Measured on real user traffic | **Not met** (synthetic data only) |

## 10. Next phase: Phase 6 (agentic AI)

LangGraph agents for the `it_action` and `hr_action` routes, with typed state, a step limit,
allow-listed tools only (no shell, no free SQL, no arbitrary network), and tool failures
handled explicitly. The intent router becomes the entry node. Carried over:
- run the RAG evaluation on Groq with your key;
- fix the abstention-containment rule (H08);
- add an escalation keyword safety net;
- re-compare MiniLM and DistilBERT on a fresh split.
