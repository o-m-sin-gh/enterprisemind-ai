# API latency benchmark: local_qwen1.5b

Run 2026-12-14T15:30:31+00:00 against http://127.0.0.1:8000 on Linux-6.18.44-fc-v1607-x86_64-with-glibc2.39 (4 CPUs). Client wall time includes HTTP; server total comes from the request trace. Numbers describe this machine and configuration only.

| Scenario | Conc. | OK | Client p50 | Client p95 | Server p50 | Req/s | LLM calls | Tokens in/out (mean) |
|---|---|---|---|---|---|---|---|---|
| smalltalk | 1 | 20/20 | 21 ms | 24 ms | 17 ms | 45.977 | 0.0 | – |
| search | 1 | 30/30 | 179 ms | 237 ms | 174 ms | 5.399 | 0.0 | – |
| ask | 1 | 6/6 | 11.6 s | 17.6 s | 11.6 s | 0.072 | 1.0 | 606.3 / 60.0 |
| agent_hr | 1 | 6/6 | 14.7 s | 48.1 s | 14.7 s | 0.039 | 2.0 | 1828.3 / 87.3 |

## Where the time goes (server spans, p50 / p95)

- **smalltalk@c1**: intent.classify 6 ms / 7 ms. Outcomes: {'smalltalk:answered': 20}
- **search@c1**: rerank 145 ms / 203 ms; retrieval 170 ms / 227 ms
- **ask@c1**: intent.classify 8 ms / 9 ms; llm.generate 11.5 s / 17.4 s; rerank 167 ms / 182 ms; retrieval 184 ms / 198 ms. Outcomes: {'rag:abstained': 1, 'rag:answered': 5}
- **agent_hr@c1**: llm.generate 14.7 s / 48.1 s; tool.get_leave_balance 3 ms / 5 ms; tool.list_my_leave_requests 3 ms / 3 ms. Outcomes: {'hr_agent:completed': 6}
