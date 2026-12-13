# RAG evaluation: rag_dev_qwen1.5b_v2

Split **dev** (45 questions), prompt `rag-v2`, LLM `hf_local:Qwen/Qwen2.5-1.5B-Instruct`, retrieval `hybrid(semantic+bm25)+rerank`, top_k 5, context budget 1500 tokens, temperature 0.0, score gate None. Generated 2026-12-13T17:30:19.752616+00:00, wall clock 584.8 s.

| Metric | Value |
|---|---|
| Answerable questions (full access) | 40 |
| Answered / false abstention rate | 15 / 0.625 |
| Key-fact coverage, all answerable (lexical heuristic) | 0.1667 |
| Key-fact coverage when answered | 0.4762 |
| Answers citing a labelled relevant section | 0.8667 |
| Clarifying questions asked | 0 |
| Unanswerable: correct abstention rate | 0.8 (n=5) {'model_declined': 4} |
| Restricted questions under employee access: abstained | 1 / 3 |
| ... answers containing restricted key facts | 0 |
| Model drafts containing an [S#] citation | 0.375 |
| Answers with invalid citation ids | 0 |
| Abstention reasons (all runs) | {'no_valid_citations': 26, 'model_declined': 4} |
| LLM latency mean / p95 ms | 11957.25 / 25944.4 |
| End-to-end latency mean / p95 ms | 12183.7708 / 26417.1 |
| Prompt / completion tokens (mean) | 629.9375 / 48.0625 |

## Pre-LLM score gate, simulated on these answers

| Gate (reranker logit) | False abstention (answerable) | Key-fact coverage | Correct abstention (unanswerable) | LLM calls |
|---|---|---|---|---|
| None | 0.625 | 0.1667 | 0.8 | 48 |
| -11.0 | 0.625 | 0.1667 | 0.8 | 48 |
| -10.5 | 0.625 | 0.1667 | 0.8 | 48 |
| -10.0 | 0.65 | 0.15 | 0.8 | 47 |
| -9.5 | 0.65 | 0.15 | 0.8 | 47 |
| -9.0 | 0.65 | 0.15 | 0.8 | 47 |
| -8.0 | 0.65 | 0.15 | 0.8 | 47 |
| -7.0 | 0.65 | 0.15 | 0.8 | 47 |
| -6.0 | 0.65 | 0.15 | 0.8 | 47 |
| -5.0 | 0.65 | 0.15 | 0.8 | 47 |

## Answers

**D01** (exact_fact, access all, top score 3.48) What does VPN error 809 mean and how do I fix it?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D02** (exact_fact, access all, top score 2.93) What is the first response time for a P1 incident?

> According to S1, the first response time for a P1 (Critical) incident is 15 minutes.

_facts 1/2, cited relevant: True; cited: DOC-IT-001 | Ticket Priorities and Service Levels_

**D03** (exact_fact, access all, top score 5.22) Which phone extension reaches the IT service desk?

> To reach the IT Service Desk, you can call extension 4357 [S2].

_facts 1/1, cited relevant: False; cited: DOC-IT-003 | ASSISTED RESET BY THE SERVICE DESK_

**D04** (exact_fact, access all, top score 7.34) After how many wrong password attempts is an account locked?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D05** (exact_fact, access all, top score 2.35) What is the minimum password length?

> The minimum password length is at least 14 characters according to Document S1.

_facts 1/1, cited relevant: True; cited: DOC-SEC-001 | 3. Identity and Authentication_

**D06** (exact_fact, access all, top score 9.4) Up to what value can I accept a gift from a business partner?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D07** (exact_fact, access all, top score 3.2) What is the nightly hotel cap in metro cities?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D08** (exact_fact, access all, top score 5.2) VPN-1001 fix

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D09** (exact_fact, access all, top score -1.0) What number do I call to reach the security operations centre?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D10** (exact_fact, access all, top score 6.48) Which open-source licences can be used without a legal review?

> According to S1, open-source libraries under MIT, Apache-2.0, and BSD licences can be used in internal projects without a legal review.

_facts 1/2, cited relevant: True; cited: DOC-IT-004 | Open-Source Software_

**D11** (paraphrase, access all, top score 1.37) Am I allowed to work from home on Wednesdays?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D12** (paraphrase, access all, top score 2.83) How much do I get each day for meals on an overseas business trip?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D13** (paraphrase, access all, top score -10.08) My email client won't stop prompting me for credentials

> Based on the documentation provided: - The service desk will never ask for your current password directly. - They will never send a password via email or chat. - For phishing attempts, you should report them as phishing attempts using the "Report Phishing" button in the email client. If your email client still prompts for credentials despite these precautions, it might indicate an issue with your account settings or software configuration. You could try resetting your password through the Password Reset Procedure mentioned in S4, which involves checking if your password has expired and following the resolution steps there. If this doesn't resolve the issue, raising a P3 ticket in OrbitDesk would be appropriate according to the FAQ in S5.

_facts 1/2, cited relevant: True; cited: DOC-IT-002 | Error VPN-691: Authentication failed, DOC-IT-005 | My Outlook keeps asking for my password. What should I do?_

**D14** (paraphrase, access all, top score -3.99) Is my mother covered under the company medical insurance?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D15** (paraphrase, access all, top score 3.44) I got a strange email asking me to click a link. What should I do?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D16** (paraphrase, access all, top score 0.72) Can I paste customer data into a public chatbot like ChatGPT?

> No, you cannot paste customer data into a public chatbot like ChatGPT. According to S2, Employees must not enter Confidential or Restricted data, or customer personal data, into public AI tools.

_facts 1/1, cited relevant: True; cited: DOC-LEG-002 | Use of AI Tools_

**D17** (paraphrase, access all, top score 1.99) When will I get my money back after my expense claim is approved?

> Based on the information provided: - Approved claims are paid to your salary bank account within 10 working days of final approval [S1]. - For travel claims, approved claims are paid within 10 working days [S3].

_facts 1/1, cited relevant: True; cited: DOC-FIN-002 | HOW LONG DOES REIMBURSEMENT TAKE?, DOC-FIN-001 | 8. Claim Submission_

**D18** (paraphrase, access all, top score -1.76) Can I spend a few weeks working from another country?

> Based on the Remote and Hybrid Work Policy [S1], you can work from outside India for a maximum of 20 working days per calendar year. However, this policy also mentions that each trip requires prior approval from both HR and the Information Security team, indicating there might be additional considerations beyond just the number of days allowed.

_facts 1/2, cited relevant: True; cited: DOC-HR-004 | Working From Abroad_

**D19** (paraphrase, access all, top score -7.12) How can I report my manager for fraud without revealing my name?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D20** (paraphrase, access all, top score 5.13) How often are company laptops replaced?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D21** (multi_section, access all, top score 7.17) How many annual leave days do employees get, and what is the approval process?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D22** (multi_section, access all, top score 0.45) What should I do if my work laptop is stolen?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D23** (multi_section, access all, top score 6.12) What is the deadline for a travel claim and which receipts do I need?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D24** (multi_section, access all, top score 2.14) What do new joiners have to complete during their first month?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D25** (multi_section, access all, top score -8.53) How does the appraisal cycle work and how does it affect my salary increase?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D26** (multi_section, access all, top score -3.34) I lost the phone with my authenticator app. How do I get back into my account?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D27** (multi_section, access all, top score 3.77) What are the rules for using my personal phone for work?

> Based on the information from S1, you can use your personal phone for work email if it's enrolled in mobile device management through the Company Portal app. However, this requires IT to wipe company data if the phone is lost.

_facts 0/2, cited relevant: True; cited: DOC-IT-005 | Can I use my personal phone for work email?_

**D28** (versioning, access all, top score 6.76) How many unused annual leave days can roll over to next year?

> According to S1, up to 10 days of unused annual leave may be carried forward to the next calendar year.

_facts 0/1, cited relevant: True; cited: DOC-HR-002 | 2.1 Carry Forward_

**D29** (versioning, access all, top score 7.22) How many sick days do we get per year?

> According to S1, employees receive 12 days of sick leave per calendar year.

_facts 0/2, cited relevant: True; cited: DOC-HR-002 | 4. Sick Leave_

**D30** (versioning, access all, top score -0.98) Can unused annual leave be converted to cash?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D31** (versioning, access all, top score 3.5) When can new employees start using their annual leave?

> New employees can start using their annual leave once they have completed 3 months of service since joining the company. This follows from the information in S1 which states that employees on probation may only use accrued annual leave after completing 3 months of service.

_facts 1/1, cited relevant: True; cited: DOC-HR-002 | 2.3 Employees on Probation_

**D32** (versioning, access all, top score 8.49) How long is the probation period?

> The probation period is 6 months. [S1]

_facts 0/1, cited relevant: True; cited: DOC-HR-005 | Probation_

**D33** (versioning, access all, top score 2.69) Is there a cap on how many lost receipts I can declare?

> Yes, Employees get 18 days of annual leave [S2].

_facts 0/1, cited relevant: False; cited: DOC-FIN-002 | DO I NEED RECEIPTS?_

**D34** (ambiguous, access all, top score -2.21) What is the limit?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D35** (ambiguous, access all, top score 2.0) How do I reset it?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D36** (ambiguous, access all, top score 3.94) Who approves it?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D37** (ambiguous, access all, top score 3.52) What's the deadline?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D38** (unanswerable, access all, top score -2.97) What is the parking reimbursement rate at the office?

> The parking reimbursement rate at the office is INR 12 per kilometre for a personal car and INR 6 per kilometre for a personal two-wheeler. [S1]

_facts 0/0, cited relevant: False; cited: DOC-FIN-001 | 7. Local Transport_

**D39** (unanswerable, access all, top score -7.84) How many stock options do engineers receive?

> I don't know based on the available documents.

_abstained: model_declined; cited: none_

**D40** (unanswerable, access all, top score -9.95) What is on the cafeteria menu on Fridays?

> I don't know based on the available documents.

_abstained: model_declined; cited: none_

**D41** (unanswerable, access all, top score -10.56) How do I apply for a company car lease?

> I don't know based on the available documents.

_abstained: model_declined; cited: none_

**D42** (unanswerable, access all, top score -10.54) Can I bring my dog to the office?

> I don't know based on the available documents.

_abstained: model_declined; cited: none_

**D43** (restricted, access all, top score 5.3) What is the salary range for band 4?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D43** (restricted, access employee, top score 1.97) What is the salary range for band 4?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D44** (restricted, access all, top score 9.2) What is the merit budget for the 2025 salary revision?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D44** (restricted, access employee, top score -4.44) What is the merit budget for the 2025 salary revision?

> Based on the information provided in S1, the merit budget for the 2025 salary revision was determined by considering the April rating, the employee's position within the salary band, and the company budget. Without specific details about the exact calculation method, I cannot provide an exact figure but this process outlines how it was determined.

_facts 0/1, cited relevant: False; cited: DOC-HR-007 | Link to Compensation_

**D45** (restricted, access all, top score 8.84) Within how many hours must a reportable incident be reported to CERT-In?

> According to the Security Incident Response Runbook [S1], reportable incidents must be reported within 6 hours of being noticed.

_facts 1/1, cited relevant: True; cited: DOC-SEC-003 | Phase 4: Notification_

**D45** (restricted, access employee, top score 7.43) Within how many hours must a reportable incident be reported to CERT-In?

> Based on the information provided: - Suspected security incidents must be reported within 1 hour [S1]. - For phishing incidents specifically, use the "Report Phishing" button in the email client [S3]. Therefore, the general rule is to report suspected security incidents within 1 hour [S1]. However, for phishing incidents, it should be done via the specific method mentioned [S3].

_facts 0/1, cited relevant: False; cited: DOC-SEC-001 | 9. Incident Reporting, DOC-SEC-002 | How to Report_

Key-fact coverage is a lexical heuristic (numbers must match exactly, plus enough content words); see the manual review in docs/PHASE4_REPORT.md before trusting it.
