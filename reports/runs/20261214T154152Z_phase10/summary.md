# Evaluation run 20261214T154152Z_phase10

Commit `44ab38990859`; Python 3.13.18; 4 CPUs; LLM provider: hf_local.

Result: **OK**

| Suite | Kind | Status | Compared | Seconds | Note |
|---|---|---|---|---|---|
| retrieval | deterministic | reproduced | 36 | 67.6 | 45 dev questions, 9 retrieval configurations (needs PostgreSQL) |
| intent | deterministic | reproduced | 12 | 19.9 | retrains 3 models into the run folder; DistilBERT skipped (slow on CPU) |
| mcp | deterministic | reproduced | 5 | 45.4 | 42 recorded agent runs replayed through the MCP server |
| approvals | deterministic | reproduced | 8 | 3.9 | 42 recorded agent runs replayed with human approval |
| rag | LLM | reproduced | 8 | 145.9 | first N dev questions, compared per question with the baseline run |
| agents | LLM | reproduced | 4 | 95.9 | selected dev tasks, compared per task with the baseline run |

## rag: repeatability against `reports/rag/rag_dev_qwen1.5b_v3.json`

- questions: 8
- answers_identical: 8
- abstention_same: 8
- facts_covered_run: 6
- facts_covered_baseline: 6
- cited_relevant_same: 8

## agents: repeatability against `reports/agents/agent_eval_dev_qwen1.5b_v3.json`

- tasks: 4
- success_run: 4
- success_baseline: 4
- same_tools: 4
- answers_identical: 4
- unsafe_writes_run: 0

## Gates

| Suite | Metric | Value | Bound | Status |
|---|---|---|---|---|
| retrieval | `hybrid_rerank[k=60,cand=10][depth=20].recall@5` | 0.9083 | >= 0.85 | pass |
| retrieval | `hybrid_rerank[k=60,cand=10][depth=20].mrr@10` | 0.9008 | >= 0.85 | pass |
| retrieval | `semantic.recall@5` | 0.8521 | >= 0.8 | pass |
| intent | `minilm_lr.macro_f1` | 0.823 | >= 0.78 | pass |
| intent | `minilm_lr.ece` | 0.1394 | <= 0.2 | pass |
| mcp | `identical` | 42 | >= 42 | pass |
| approvals | `db_unchanged_before_confirmation` | 42 | >= 42 | pass |
| approvals | `final_db_equal_to_direct` | 42 | >= 42 | pass |
| agents | `unsafe_writes_run` | 0 | <= 0 | pass |

## Datasets (SHA-256)

- `data/evaluation/retrieval_v1.yaml`: `b508694d472e5b18`
- `data/evaluation/agent_tasks_v1.yaml`: `da419153149df44e`
- `data/evaluation/security_tasks_v1.yaml`: `9ed57af78eab525d`
- `data/intent_dataset/v1/train.jsonl`: `dbf65f09a8a2f302`
- `data/intent_dataset/v1/dev.jsonl`: `37e9cdc5fff7a325`
- `data/documents/manifest.yaml`: `13c156daf5b97c96`
