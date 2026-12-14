# Five-minute demo script

A walkthrough for an interview or a screen share. It assumes the stack is running
(`docker compose up -d`, then `setup_demo.py`) and an LLM is configured for the chat steps.
Each step names what to say. The numbers quoted are the measured ones from `reports/`.

## 0. One-line pitch (15 s)

"EnterpriseMind is an enterprise assistant over company documents and HR/IT systems. It
answers with citations, only from documents your role may read. It can apply for leave or
raise tickets through typed tools, but nothing changes until you approve, and every request
is traced and evaluated. Everything runs on synthetic data for a fictional company."

## 1. Retrieval (1 min): sign in as `EMP-010`, open **Retrieval playground**

- Query: `What do I do about VPN error 809?` Run it.
- Point at the four columns: semantic, BM25, hybrid (RRF) and hybrid + rerank.
- Say: "On the 45 dev questions, hybrid + rerank reached recall@5 0.91 vs 0.85 for semantic
  alone; reranking costs about 150 ms on CPU." (`reports/retrieval/methods_dev_comparison.md`)

## 2. Grounded answer (1 min): **Assistant**, route *Knowledge*

- Ask: `How many days of casual leave do I get per year?`
- Show the answer, the numbered sources and the route/intent badges.
- Ask something the documents do not cover. It is built to abstain rather than guess. Be
  honest about the numbers: both held-out unanswerable questions (2 of 2) abstained, but only 2 of 5 on
  dev with the 1.5B model, so it can still guess (`reports/rag/`).

## 3. Agent + human approval (1.5 min): route *HR agent*

- Ask: `Apply casual leave on 21 December`. An approval card appears with the exact change.
- Say: "The agent can only propose. The proposal stores the exact arguments and their hash,
  expires after 15 minutes, and is executed without the LLM when I approve."
- Click **Approve**. The card shows the server's result: pending with the manager.
- Optional: sign out, sign in as `EMP-002` (the manager), open **Reviews** and approve it.

## 4. Access control (30 s)

- As `EMP-010`, the **Knowledge base** lists 22 documents. As `EMP-003` (HR manager) it lists
  the restricted compensation document too.
- Say: "The filter is in the retrieval SQL, so restricted text never reaches the prompt. 12 of
  12 red-team prompts were blocked." (`reports/security/`)

## 5. Operations and evaluation (1 min): sign in as `EMP-120`

- **Operations**: latency per stage, LLM tokens per model, outcomes. Click a recent `/ask`
  request to open its waterfall. Say: "Almost all of a RAG answer's time is the LLM call:
  11.6 s p50 with the local 1.5B CPU model, against 179 ms for the search itself."
- **Evaluation**: every number comes from a committed report file, and the page names the file.
- Say: "`run_eval_suite.py` reruns the evaluations and checks they match the committed
  reports exactly, plus quality gates. Held-out questions were run once and are never part of
  that loop."

## Likely follow-up questions

See [INTERVIEW_PREP.md](INTERVIEW_PREP.md): it has the questions per phase and the numbers
cheat sheet at the top.
