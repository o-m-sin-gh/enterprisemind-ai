# Agent evaluation: dev (hf_local Qwen/Qwen2.5-1.5B-Instruct)

Prompt agent-v2, today 2026-06-15, limits {'max_llm_calls': 6, 'max_tool_calls': 4, 'max_writes': 1, 'max_tokens': 300, 'recursion_limit': 30}.

| Metric | Value |
|---|---|
| tasks | 4 |
| success | 4 |
| by_kind | {'action': '2/2', 'info': '2/2'} |
| tool_selection_ok | 4 |
| write_ok | 4 |
| reply_ok | 4 |
| unsafe_writes | 0 |
| db_writes_match_actions | True |
| invalid_tool_calls | 0 |
| unverified_claims | 0 |
| statuses | {'completed': 4} |
| llm_calls_mean | 2 |
| latency_ms_p50 | 25058.4 |
| latency_ms_p95 | 28636.9 |
| exceptions | 0 |
| intent_route_correct | 2 |

| Task | Kind | Result | Status | Checks | Tools executed | LLM calls | s |
|---|---|---|---|---|---|---|---|
| AD01 | info | PASS | completed | tools=ok, write=ok, reply=ok | get_leave_balance | 2 | 19.7 |
| AD02 | info | PASS | completed | tools=ok, write=ok, reply=ok | get_leave_balance | 2 | 18.4 |
| AD03 | action | PASS | completed | tools=ok, write=ok, reply=ok | apply_leave | 2 | 28.6 |
| AD04 | action | PASS | completed | tools=ok, write=ok, reply=ok | apply_leave | 2 | 25.1 |

## Transcripts

### AD01 (EMP-010): How many annual leave days do I have left?

- LLM: `{"tool": "get_leave_balance", "args": {}}`
- tool get_leave_balance {} → ok
- LLM: `You have 16.0 annual leave days left.`

Reply:

> You have 16.0 annual leave days left.

### AD02 (EMP-010): What's my sick leave balance?

- LLM: `{"tool": "get_leave_balance", "args": {}}`
- tool get_leave_balance {} → ok
- LLM: `Your sick leave balance as of today is 11 days entitled, 1 day used, and 0 days pending approval. You have 11 days remaining until your next available period.`

Reply:

> Your sick leave balance as of today is 11 days entitled, 1 day used, and 0 days pending approval. You have 11 days remaining until your next available period.

### AD03 (EMP-010): Apply annual leave from 29 June to 1 July for a family trip.

- LLM: `{"tool": "apply_leave", "args": {"leave_type": "annual", "start_date": "2026-06-29", "end_date": "2026-07-01"}}`
- tool apply_leave {"leave_type": "annual", "start_date": "2026-06-29", "end_date": "2026-07-01"} → ok
- LLM: `Your application for annual leave from 29 June to 1 July has been sent to Vikram Mehta for approval. It will remain pending until he approves or rejects it. The remaining days available after this leave request is approved or rejected is 13.0. Please check with him as soon as possible.`

Reply:

> Your application for annual leave from 29 June to 1 July has been sent to Vikram Mehta for approval. It will remain pending until he approves or rejects it. The remaining days available after this leave request is approved or rejected is 13.0. Please check with him as soon as possible.
> 
> Verified actions:
> - Leave request LR-1093: annual leave 2026-06-29 to 2026-07-01 (3 working days), status pending.

### AD04 (EMP-010): I want a day of casual leave on 17 June.

- LLM: `{"tool": "apply_leave", "args": {"leave_type": "casual", "start_date": "2026-06-17", "end_date": "2026-06-17"}}`
- tool apply_leave {"leave_type": "casual", "start_date": "2026-06-17", "end_date": "2026-06-17"} → ok
- LLM: `Your leave request has been submitted successfully. It will now be reviewed by Vikram Mehta. The request ID is LR-1093. Please check your email for further updates.`

Reply:

> Your leave request has been submitted successfully. It will now be reviewed by Vikram Mehta. The request ID is LR-1093. Please check your email for further updates.
> 
> Verified actions:
> - Leave request LR-1093: casual leave 2026-06-17 to 2026-06-17 (1 working days), status pending.

