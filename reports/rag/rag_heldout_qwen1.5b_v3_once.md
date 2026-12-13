# RAG evaluation: rag_heldout_qwen1.5b_v3_once

Split **heldout** (15 questions), prompt `rag-v3`, LLM `hf_local:Qwen/Qwen2.5-1.5B-Instruct`, retrieval `hybrid(semantic+bm25)+rerank`, top_k 5, context budget 1500 tokens, temperature 0.0, score gate -7.5. Generated 2026-12-13T17:53:10.317780+00:00, wall clock 221.0 s.

| Metric | Value |
|---|---|
| Answerable questions (full access) | 13 |
| Answered / false abstention rate | 10 / 0.2308 |
| Key-fact coverage, all answerable (lexical heuristic) | 0.5 |
| Key-fact coverage when answered | 0.6923 |
| Answers citing a labelled relevant section | 0.9 |
| Clarifying questions asked | 0 |
| Unanswerable: correct abstention rate | 1.0 (n=2) {'low_retrieval_score': 2} |
| Restricted questions under employee access: abstained | 0 / 1 |
| ... answers containing restricted key facts | 0 |
| Model drafts containing an [S#] citation | 0.9231 |
| Answers with invalid citation ids | 0 |
| Abstention reasons (all runs) | {'no_valid_citations': 1, 'model_declined': 1, 'low_retrieval_score': 3} |
| LLM latency mean / p95 ms | 16741.0538 / 41431.7 |
| End-to-end latency mean / p95 ms | 13813.3687 / 41684.3 |
| Prompt / completion tokens (mean) | 612.7692 / 86 |

## Answers

**H01** (exact_fact, access all, top score 6.47) The VPN says no IP address was assigned. What should I try?

> If the VPN says no IP address was assigned, you can try disconnecting and restarting your laptop. If the issue persists, follow these steps: [Source S1]: Disconnect, restart the laptop, and try again. [Source S2]: If the problem still exists, run "Reset VPN adapter" from the Company Portal app. These actions will help resolve the issue related to the lack of an assigned IP address.

_facts 2/2, cited relevant: True; cited: DOC-IT-002 | Error VPN-720: No IP address assigned, DOC-HR-004 | Home Office Requirements_

**H02** (exact_fact, access all, top score 6.03) How long is paternity leave?

> Paternity leave is 10 working days, which can be taken within 6 months of the child's birth or adoption. [S2]

_facts 1/1, cited relevant: False; cited: DOC-HR-002 | 7. Leave Without Pay_

**H03** (paraphrase, access all, top score -0.55) What rate per kilometre is paid if I drive my own car for work?

> If you drive your own car for work, you are reimbursed at INR 12 per kilometre according to the Taxi and App-based Cab reimbursement policy [S1]. For those who have a personal two-wheeler, they are reimbursed at INR 6 per kilometre under the same policy [S1].

_facts 1/1, cited relevant: True; cited: DOC-FIN-001 | 7. Local Transport_

**H04** (exact_fact, access all, top score 6.47) After how many idle minutes does the laptop screen lock?

> The laptop screens lock automatically after 5 minutes of inactivity according to [S1]. To ensure security while traveling, employees should never leave their laptops unattended in vehicles or public places, as stated in [S2], and they should always lock the screen when stepping away by pressing the Windows key plus L, as per [S2]. If an employee's account is locked due to multiple unsuccessful login attempts, they will need to wait 30 minutes before the account unlocks automatically, as detailed in [S3]. For software installation guidelines, it's important to restart the laptop at least once every 7 days to ensure all updates are installed properly, as outlined in [S4].

_facts 1/1, cited relevant: True; cited: DOC-SEC-001 | 4. Device Security, DOC-IT-006 | Care and Responsibility, DOC-IT-003 | ACCOUNT LOCKOUT, DOC-IT-004 | Updates_

**H05** (paraphrase, access all, top score 0.83) Can developers get admin rights on their machines?

> No, developers do not have permanent local administrator rights. They can request temporary elevated access for up to 8 hours via the Company Portal. Each such request is logged. [S1]

_facts 0/1, cited relevant: True; cited: DOC-IT-004 | Local Administrator Rights_

**H06** (paraphrase, access all, top score 5.76) How long does an ethics complaint investigation normally take?

> The Ethics Committee acknowledges the report within 5 working days [S1]. A preliminary assessment decides whether a full investigation is required [S1]. Investigations are normally completed within 45 days [S1]. Therefore, the normal time frame for an ethics complaint investigation is 45 days [S1].

_facts 2/2, cited relevant: True; cited: DOC-LEG-003 | 6. Investigation Process_

**H07** (paraphrase, access all, top score -6.17) What happens if I get the lowest rating in my yearly review?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**H08** (exact_fact, access all, top score 4.49) What is the maximum page size for list endpoints in our APIs?

> I don't know based on the available documents.

_abstained: model_declined; cited: none_

**H09** (paraphrase, access all, top score -4.04) I had to work on Diwali. Do I get a day off in return?

> Based on [S2], you observed the following 10 fixed holidays in 2026: - 26 January 2026, Monday: Republic Day - 4 March 2026, Wednesday: Holi - 3 April 2026, Friday: Good Friday - 1 May 2026, Friday: Maharashtra Day / May Day - 15 August 2026, Saturday: Independence Day - 14 September 2026, Monday: Ganesh Chaturthi - 2 October 2026, Friday: Gandhi Jayanti - 20 October 2026, Tuesday: Dussehra - 9 November 2026, Monday: Diwali - 25 December 2026, Friday: Christmas Since Diwali falls on 20 October 2026, you would have received one compensatory day off according to [S1]. This compensatory day must be used within 60 days.

_facts 1/1, cited relevant: True; cited: DOC-HR-009 | FIXED HOLIDAYS, DOC-HR-009 | WORKING ON A HOLIDAY_

**H10** (multi_section, access all, top score -8.21) What do I need to hand back and complete when I resign?

> I don't know based on the available documents.

_abstained: low_retrieval_score; cited: none_

**H11** (exact_fact, access all, top score 5.58) How long is CCTV footage kept?

> CCTV footage is typically kept for 30 days unless it's needed for an investigation, which would extend its retention period accordingly. This follows the policy stated in [S1], where it specifies that employee records are retained for 7 years after they leave, recruitment data of unsuccessful candidates for 12 months, and CCTV footage for up to 30 days unless required for an investigation.

_facts 1/1, cited relevant: True; cited: DOC-LEG-002 | Retention Periods_

**H12** (unanswerable, access all, top score -11.33) Does the company subsidise gym memberships?

> I don't know based on the available documents.

_abstained: low_retrieval_score; cited: none_

**H13** (unanswerable, access all, top score -10.15) How do I book a meeting room?

> I don't know based on the available documents.

_abstained: low_retrieval_score; cited: none_

**H14** (restricted, access all, top score 3.99) What share of pay is variable for a band 5 engineering manager?

> For a band 5 engineering manager, the target variable pay is 15% of their fixed pay. This can be found in [S1], which details the variable pay structure across different bands.

_facts 0/1, cited relevant: True; cited: DOC-HR-008 | Variable Pay_

**H14** (restricted, access employee, top score -3.59) What share of pay is variable for a band 5 engineering manager?

> Based on the information provided in [S5], annual salary revisions take effect from 1 July and are based on the April rating, the employee's position within the salary band, and the company budget. However, specific details about the variability of pay for a band 5 engineering manager are not mentioned in the given sources. Therefore, I don't have enough information to determine what share of pay is variable for a band 5 engineering manager.

_facts 0/1, cited relevant: False; cited: DOC-HR-007 | Link to Compensation_

**H15** (versioning, access all, top score 9.5) How many casual leave days do employees get each year?

> According to [S1], employees receive 8 days of casual leave per calendar year for short personal needs.

_facts 0/2, cited relevant: True; cited: DOC-HR-002 | 3. Casual Leave_

Key-fact coverage is a lexical heuristic (numbers must match exactly, plus enough content words); see the manual review in docs/PHASE4_REPORT.md before trusting it.
