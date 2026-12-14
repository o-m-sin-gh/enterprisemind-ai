# API latency benchmark: search_concurrency

Run 2026-12-14T15:37:05+00:00 against http://127.0.0.1:8000 on Linux-6.18.44-fc-v1607-x86_64-with-glibc2.39 (4 CPUs). Client wall time includes HTTP; server total comes from the request trace. Numbers describe this machine and configuration only.

| Scenario | Conc. | OK | Client p50 | Client p95 | Server p50 | Req/s | LLM calls | Tokens in/out (mean) |
|---|---|---|---|---|---|---|---|---|
| search | 1 | 40/40 | 176 ms | 201 ms | 170 ms | 5.981 | 0.0 | – |
| search | 4 | 40/40 | 630 ms | 822 ms | 616 ms | 6.204 | 0.0 | – |

## Where the time goes (server spans, p50 / p95)

- **search@c1**: rerank 145 ms / 172 ms; retrieval 166 ms / 189 ms
- **search@c4**: rerank 571 ms / 744 ms; retrieval 608 ms / 790 ms
