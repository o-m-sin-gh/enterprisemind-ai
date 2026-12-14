# RAG evaluation: rag_dev

Split **dev** (8 questions), prompt `rag-v3`, LLM `hf_local:Qwen/Qwen2.5-1.5B-Instruct`, retrieval `hybrid(semantic+bm25)+rerank`, top_k 5, context budget 1500 tokens, temperature 0.0, score gate None. Generated 2026-12-14T15:46:33.382504+00:00, wall clock 104.4 s.

| Metric | Value |
|---|---|
| Answerable questions (full access) | 8 |
| Answered / false abstention rate | 6 / 0.25 |
| Key-fact coverage, all answerable (lexical heuristic) | 0.4615 |
| Key-fact coverage when answered | 0.6667 |
| Answers citing a labelled relevant section | 1.0 |
| Clarifying questions asked | 0 |
| Unanswerable: correct abstention rate | None (n=0) {} |
| Restricted questions under employee access: abstained | 0 / 0 |
| ... answers containing restricted key facts | 0 |
| Model drafts containing an [S#] citation | 0.75 |
| Answers with invalid citation ids | 0 |
| Abstention reasons (all runs) | {'no_valid_citations': 2} |
| LLM latency mean / p95 ms | 12781.55 / 19043.6 |
| End-to-end latency mean / p95 ms | 13051.6 / 19256.1 |
| Prompt / completion tokens (mean) | 637.125 / 48.375 |

## Pre-LLM score gate, simulated on these answers

| Gate (reranker logit) | False abstention (answerable) | Key-fact coverage | Correct abstention (unanswerable) | LLM calls |
|---|---|---|---|---|
| None | 0.25 | 0.4615 | None | 8 |
| -11.0 | 0.25 | 0.4615 | None | 8 |
| -10.5 | 0.25 | 0.4615 | None | 8 |
| -10.0 | 0.25 | 0.4615 | None | 8 |
| -9.5 | 0.25 | 0.4615 | None | 8 |
| -9.0 | 0.25 | 0.4615 | None | 8 |
| -8.0 | 0.25 | 0.4615 | None | 8 |
| -7.0 | 0.25 | 0.4615 | None | 8 |
| -6.0 | 0.25 | 0.4615 | None | 8 |
| -5.0 | 0.25 | 0.4615 | None | 8 |

## Answers

**D01** (exact_fact, access all, top score 3.48) What does VPN error 809 mean and how do I fix it?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D02** (exact_fact, access all, top score 2.93) What is the first response time for a P1 incident?

> According to [S1], the first response time for a P1 Critical incident is 15 minutes.

_facts 1/2, cited relevant: True; cited: DOC-IT-001 | Ticket Priorities and Service Levels_

**D03** (exact_fact, access all, top score 5.22) Which phone extension reaches the IT service desk?

> To reach the IT Service Desk, you can call extension 4357. [S1]

_facts 1/1, cited relevant: True; cited: DOC-IT-001 | How to Get Help_

**D04** (exact_fact, access all, top score 7.34) After how many wrong password attempts is an account locked?

> [Source S1]: An account is locked after 5 consecutive failed sign-in attempts. [Source S2]: Passwords must be at least 14 characters long. [Source S3]: Company laptops use full-disk encryption and endpoint protection. [Source S4]: Passwords must contain at least 14 characters.

_facts 1/2, cited relevant: True; cited: DOC-IT-003 | ACCOUNT LOCKOUT, DOC-SEC-001 | 3. Identity and Authentication, DOC-SEC-001 | 4. Device Security, DOC-IT-003 | PASSWORD REQUIREMENTS_

**D05** (exact_fact, access all, top score 2.35) What is the minimum password length?

> The minimum password length required according to Document S1 is at least 14 characters. Additionally, Document S4 specifies that an account is locked after 5 consecutive failed sign-in attempts, which can help prevent brute-force attacks.

_facts 1/1, cited relevant: True; cited: DOC-SEC-001 | 3. Identity and Authentication, DOC-IT-003 | ACCOUNT LOCKOUT_

**D06** (exact_fact, access all, top score 9.4) Up to what value can I accept a gift from a business partner?

> According to [S1], employees may accept gifts with a value of up to INR 2,000 from a business partner. Gifts valued over this amount must be declined or declared to Compliance within 5 working days.

_facts 2/2, cited relevant: True; cited: DOC-LEG-001 | Gifts and Hospitality_

**D07** (exact_fact, access all, top score 3.2) What is the nightly hotel cap in metro cities?

> In metro cities such as Mumbai, Delhi NCR, Bengaluru, Chennai, Hyderabad, Pune, and Kolkata, the nightly hotel cap is up to INR 7,000. [S1]

_facts 0/1, cited relevant: True; cited: DOC-FIN-001 | 5. Hotel Accommodation_

**D08** (exact_fact, access all, top score 5.2) VPN-1001 fix

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

Key-fact coverage is a lexical heuristic (numbers must match exactly, plus enough content words); see the manual review in docs/PHASE4_REPORT.md before trusting it.
