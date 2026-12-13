# RAG evaluation: rag_dev_qwen1.5b_v3

Split **dev** (45 questions), prompt `rag-v3`, LLM `hf_local:Qwen/Qwen2.5-1.5B-Instruct`, retrieval `hybrid(semantic+bm25)+rerank`, top_k 5, context budget 1500 tokens, temperature 0.0, score gate None. Generated 2026-12-13T17:47:54.198984+00:00, wall clock 960.0 s.

| Metric | Value |
|---|---|
| Answerable questions (full access) | 40 |
| Answered / false abstention rate | 32 / 0.2 |
| Key-fact coverage, all answerable (lexical heuristic) | 0.4833 |
| Key-fact coverage when answered | 0.6042 |
| Answers citing a labelled relevant section | 0.9375 |
| Clarifying questions asked | 0 |
| Unanswerable: correct abstention rate | 0.4 (n=5) {'model_declined': 2} |
| Restricted questions under employee access: abstained | 0 / 3 |
| ... answers containing restricted key facts | 0 |
| Model drafts containing an [S#] citation | 0.7917 |
| Answers with invalid citation ids | 0 |
| Abstention reasons (all runs) | {'no_valid_citations': 7, 'model_declined': 3} |
| LLM latency mean / p95 ms | 19816.5312 / 47348.2 |
| End-to-end latency mean / p95 ms | 19999.0187 / 47532.2 |
| Prompt / completion tokens (mean) | 622.375 / 100.2083 |

## Pre-LLM score gate, simulated on these answers

| Gate (reranker logit) | False abstention (answerable) | Key-fact coverage | Correct abstention (unanswerable) | LLM calls |
|---|---|---|---|---|
| None | 0.2 | 0.4833 | 0.4 | 48 |
| -11.0 | 0.2 | 0.4833 | 0.4 | 48 |
| -10.5 | 0.2 | 0.4833 | 0.4 | 48 |
| -10.0 | 0.225 | 0.45 | 0.4 | 47 |
| -9.5 | 0.225 | 0.45 | 0.6 | 46 |
| -9.0 | 0.225 | 0.45 | 0.6 | 46 |
| -8.0 | 0.225 | 0.45 | 0.6 | 46 |
| -7.0 | 0.25 | 0.45 | 0.8 | 44 |
| -6.0 | 0.25 | 0.45 | 0.8 | 44 |
| -5.0 | 0.25 | 0.45 | 0.8 | 44 |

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

**D09** (exact_fact, access all, top score -1.0) What number do I call to reach the security operations centre?

> To reach the security operations center (SOC), you should dial extension 7110. This number is listed under the Emergency Contacts section in [S1]. Additionally, there's an option to contact them directly by calling the SOC hotline on extension 7110, which is accessible 24/7 according to [S1].

_facts 1/1, cited relevant: True; cited: DOC-SEC-003 | Emergency Contacts_

**D10** (exact_fact, access all, top score 6.48) Which open-source licences can be used without a legal review?

> According to [S1], open-source libraries under MIT, Apache-2.0, and BSD licenses may be used in internal projects without requiring a legal review.

_facts 1/2, cited relevant: True; cited: DOC-IT-004 | Open-Source Software_

**D11** (paraphrase, access all, top score 1.37) Am I allowed to work from home on Wednesdays?

> Yes, according to [S2], Orbitra Solutions follows a hybrid model where employees work from the office at least 3 days per week and may work remotely for up to 2 days per week. Tuesday and Wednesday are anchor days on which all team members are expected to be in the office. Therefore, yes, you are allowed to work from home on Wednesdays.

_facts 1/1, cited relevant: True; cited: DOC-HR-004 | Hybrid Work Model_

**D12** (paraphrase, access all, top score 2.83) How much do I get each day for meals on an overseas business trip?

> For meals during an overseas business trip, you receive a daily allowance of INR 2,500 per day. This amount includes meals and incidental expenses. However, if meals are provided by a client or conference, the allowance is reduced by 50%. [S1]

_facts 1/2, cited relevant: True; cited: DOC-FIN-001 | 6. Daily Allowance (Per Diem)_

**D13** (paraphrase, access all, top score -10.08) My email client won't stop prompting me for credentials

> Based on [S5], you may need to sign out of all Office applications, restart your laptop, and try signing back in. If this doesn't resolve the issue, raising a P3 ticket in OrbitDesk might help.

_facts 2/2, cited relevant: True; cited: DOC-IT-005 | My Outlook keeps asking for my password. What should I do?_

**D14** (paraphrase, access all, top score -3.99) Is my mother covered under the company medical insurance?

> Based on [S2], all permanent employees are covered by a group health insurance family floater of INR 5 lakh. Since your mother is part of your employment, she would likely be included in this coverage. However, I cannot confirm her specific inclusion without more detailed information about her status within the organization.

_facts 0/1, cited relevant: True; cited: DOC-HR-001 | 5.2 Health Insurance_

**D15** (paraphrase, access all, top score 3.44) I got a strange email asking me to click a link. What should I do?

> If you receive a suspicious email asking you to click a link, do not click it. Instead, report the email as a phishing attempt using the "Report Phishing" button. Follow the Security Incident Reporting Procedure. [S1]

_facts 1/2, cited relevant: True; cited: DOC-IT-005 | What should I do if I receive a suspicious email?_

**D16** (paraphrase, access all, top score 0.72) Can I paste customer data into a public chatbot like ChatGPT?

> Based on [S1], you cannot use public AI chatbots to input confidential or restricted information. According to [S2], entering Confidential or Restricted data into public AI tools is prohibited. Therefore, no, you cannot paste customer data into a public chatbot like ChatGPT.

_facts 1/1, cited relevant: True; cited: DOC-SEC-001 | 7. Acceptable Use of AI Tools, DOC-LEG-002 | Use of AI Tools_

**D17** (paraphrase, access all, top score 1.99) When will I get my money back after my expense claim is approved?

> Based on [S1], approved claims are paid to your salary bank account within 10 working days of final approval. According to [S2], your reporting manager approves the claim first, followed by possible additional approvals from the department head if the amount exceeds INR 50,000. Regarding [S3], travel claims must be submitted in OrbitExpense within 30 days of returning from the trip. Itemised receipts are required for all expenses above INR 500 except the daily allowance. Approved claims are paid within 10 working days. Finally, according to [S4], claims must be submitted within 30 days of the expense date. Claims older than 90 days are rejected automatically. Therefore, you can expect to receive your money back within 10 working days after submitting an approved claim.

_facts 1/1, cited relevant: True; cited: DOC-FIN-002 | HOW LONG DOES REIMBURSEMENT TAKE?, DOC-FIN-002 | WHO APPROVES MY CLAIM?, DOC-FIN-001 | 8. Claim Submission, DOC-FIN-002 | WHAT IS THE DEADLINE FOR SUBMITTING A CLAIM?_

**D18** (paraphrase, access all, top score -1.76) Can I spend a few weeks working from another country?

> Based on [S1], you can work from outside India for a maximum of 20 working days per calendar year. However, this limit applies to trips requiring prior approval from both HR and the Information Security team, due to tax, data-protection, and export-control obligations. According to [S2], employees must work from the office at least 3 days a week, with Tuesday and Wednesday being anchor days. The Remote and Hybrid Work Policy specifies that eligibility, working from abroad, and allowances apply here. Regarding [S3], yes, casual leave may be combined with annual leave; however, casual leave on its own is limited to 3 consecutive days. Finally, referring to [S4], Orbitra Solutions follows a hybrid model where employees work from the office at least 3 days per week and may work remotely for up to 2 days per week. Tuesday and Wednesday are considered anchor days when all team members are expected to be in the office. Therefore, while there's no explicit mention of spending several weeks abroad, the policy allows for occasional absences under certain conditions.

_facts 1/2, cited relevant: True; cited: DOC-HR-004 | Working From Abroad, DOC-HR-001 | 3. Hybrid Work, DOC-HR-006 | CAN I TAKE CASUAL LEAVE AND ANNUAL LEAVE TOGETHER?, DOC-HR-004 | Hybrid Work Model_

**D19** (paraphrase, access all, top score -7.12) How can I report my manager for fraud without revealing my name?

> To report your manager for fraud anonymously according to the Whistleblower Policy, you can contact the independent ethics hotline via phone or web form. This channel allows anonymous reports. Additionally, you can send an email to ethics@orbitra.example. Both methods are confidential and secure. [S1]

_facts 0/2, cited relevant: False; cited: DOC-LEG-003 | 2. What Can Be Reported_

**D20** (paraphrase, access all, top score 5.13) How often are company laptops replaced?

> Company laptops are refreshed every 4 years according to the DOC-IT-006 policy. Earlier replacements require a confirmed hardware fault by IT. [S1]

_facts 1/1, cited relevant: True; cited: DOC-IT-006 | Refresh Cycle_

**D21** (multi_section, access all, top score 7.17) How many annual leave days do employees get, and what is the approval process?

> [Source S2]: Permanent employees are entitled to 18 days of annual leave per calendar year. [Source S1]: Annual leave accrues at 1.5 days per completed month of service. [Source S1]: Employees submit the request in OrbitHR, the HR self-service portal. [Source S1]: The reporting manager approves or rejects the request within 3 working days. [Source S1]: If the manager takes no action within 3 working days, the request is automatically escalated to the skip-level manager. [Source S1]: Leave of more than 15 consecutive days also requires approval from the HR Business Partner. [Source S1]: Sick leave may be applied for retrospectively within 2 working days of returning to work.

_facts 2/2, cited relevant: True; cited: DOC-HR-002 | 2. Annual Leave, DOC-HR-002 | 6. Leave Approval Process_

**D22** (multi_section, access all, top score 0.45) What should I do if my work laptop is stolen?

> If your work laptop is stolen, you should report it to IT immediately by contacting them via OrbitDesk or extension 4357. Additionally, follow the steps outlined in the [S1] document, which advises reporting the theft within 24 hours and obtaining a police report for stolen devices. If there's repeated loss due to negligence, the policy suggests recovering the depreciated device cost.

_facts 2/3, cited relevant: True; cited: DOC-IT-006 | Loss or Theft_

**D23** (multi_section, access all, top score 6.12) What is the deadline for a travel claim and which receipts do I need?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D24** (multi_section, access all, top score 2.14) What do new joiners have to complete during their first month?

> [Source S1] New joiners receive a welcome email 7 days before their joining date with their employee ID, reporting manager, office location, and a link to complete pre-joining documentation in OrbitHR. Documents required include identity proof, address proof, educational certificates, and previous employment relieving letters. [Source S2] Every new joiner is assigned a buddy from their team for the first 90 days. The buddy helps with tools, team practices, and introductions, and is not responsible for performance evaluation. [Source S3] The following courses must be completed in the learning portal within 30 days of joining: Information Security Awareness, Prevention of Sexual Harassment (POSH), and Code of Business Conduct. [Source S4] Annual leave accrues from the date of joining, but employees on probation may only use accrued annual leave after completing 3 months of service. [Source S5] During their first week, new joiners are expected to complete the following tasks: 1. Complete their profile and bank details in OrbitHR. 2. Enrol in health insurance and add dependants. 3. Install the OrbitConnect VPN and test remote access. 4. Read the Employee Handbook, Leave Policy, and Code of Business Conduct. 5. Agree a 30-60-90 day plan with their manager.

_facts 1/2, cited relevant: True; cited: DOC-HR-005 | Before Day 1, DOC-HR-005 | Onboarding Buddy, DOC-HR-005 | Mandatory Training, DOC-HR-002 | 2.3 Employees on Probation, DOC-HR-005 | First Week Checklist_

**D25** (multi_section, access all, top score -8.53) How does the appraisal cycle work and how does it affect my salary increase?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D26** (multi_section, access all, top score -3.34) I lost the phone with my authenticator app. How do I get back into my account?

> [I'm sorry, but I don't have enough information about your specific situation to provide guidance. Please contact the IT Service Desk on extension 4357 or report the issue via OrbitDesk.] [S5]

_facts 0/2, cited relevant: False; cited: DOC-IT-006 | Loss or Theft_

**D27** (multi_section, access all, top score 3.77) What are the rules for using my personal phone for work?

> [I can use my personal phone for work email.] [S1] [However, I need to enroll my personal phone in mobile device management through the Company Portal app to ensure proper management and protection of company data.] [S1] [For home office requirements, I need a stable internet connection of at least 50 Mbps, a private space for confidential calls, and the use of the OrbitConnect VPN for accessing internal systems.] [S2] [Regarding BYOD policy, personal phones and tablets can access company email and chat only after enrollment in mobile device management through the Company Portal app. Personal laptops cannot connect to internal systems.] [S3] [In terms of code of conduct, while company assets, data, and time are for business purposes, limited personal use of devices is allowed if it complies with the Information Security Policy.] [S4] [Finally, under the data privacy policy principles, collecting only the personal data needed for a stated purpose, using personal data only for its collection purpose, keeping personal data accurate and up-to-date, retaining personal data only as necessary, and protecting personal data appropriately are essential guidelines.] [S5]

_facts 1/2, cited relevant: True; cited: DOC-IT-005 | Can I use my personal phone for work email?, DOC-HR-004 | Home Office Requirements, DOC-IT-006 | Bring Your Own Device (BYOD), DOC-LEG-001 | Use of Company Assets, DOC-LEG-002 | Principles_

**D28** (versioning, access all, top score 6.76) How many unused annual leave days can roll over to next year?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D29** (versioning, access all, top score 7.22) How many sick days do we get per year?

> According to [S1], employees receive 12 days of sick leave per calendar year. A medical certificate from a registered medical practitioner is required for sick leave longer than 2 consecutive working days.

_facts 1/2, cited relevant: True; cited: DOC-HR-002 | 4. Sick Leave_

**D30** (versioning, access all, top score -0.98) Can unused annual leave be converted to cash?

> Unused annual leave can be carried forward to the next calendar year if it exceeds 10 days. Above 10 days, any remaining balance lapses on December 31st unless it is encashed by the employee before then. [S1] Encashment of unused annual leave occurs at year-end when employees have up to 5 days left over from their total entitlement. The amount is calculated on basic salary and paid during the January payroll. [S2] For employees who are on probation, they can only use accrued annual leave after completing three months of service. This restriction does not apply to permanent employees. [S4] Permanent employees are entitled to 18 days of annual leave per calendar year. Annual leave accrues at a rate of 1.5 days per completed month of service. [S5]

_facts 0/1, cited relevant: True; cited: DOC-HR-002 | 2.1 Carry Forward, DOC-HR-002 | 2.2 Encashment, DOC-HR-002 | 2.3 Employees on Probation, DOC-HR-002 | 2. Annual Leave_

**D31** (versioning, access all, top score 3.5) When can new employees start using their annual leave?

> New employees can start accruing annual leave from the date they join the company. However, employees on probation may only use accrued annual leave after completing 3 months of service. [S1]

_facts 1/1, cited relevant: True; cited: DOC-HR-002 | 2.3 Employees on Probation_

**D32** (versioning, access all, top score 8.49) How long is the probation period?

> The probation period is 6 months according to both [S1] and [S2]. [S2] also mentions that this period can be extended once by up to 3 months if necessary. [S3] confirms that hybrid work is available to employees who have completed their probation period. [S4] indicates that annual leave accrues from the date of joining, but employees on probation may only use accrued annual leave after completing 3 months of service. [S5] does not provide specific details about the length of the probation period but notes that employee records are retained for 7 years after the employee leaves.

_facts 1/1, cited relevant: True; cited: DOC-HR-005 | Probation, DOC-HR-001 | 9. Probation and Confirmation, DOC-HR-004 | Eligibility, DOC-HR-002 | 2.3 Employees on Probation, DOC-LEG-002 | Retention Periods_

**D33** (versioning, access all, top score 2.69) Is there a cap on how many lost receipts I can declare?

> I don't know based on the available documents.

_abstained: model_declined; cited: none_

**D34** (ambiguous, access all, top score -2.21) What is the limit?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D35** (ambiguous, access all, top score 2.0) How do I reset it?

> I don't know based on the available documents.

_abstained: no_valid_citations; cited: none_

**D36** (ambiguous, access all, top score 3.94) Who approves it?

> The reporting manager approves the claim first. For claims above INR 50,000, the department head's approval is required. [S1] For domestic travel, the reporting manager's approval is needed before booking. For international travel, both the reporting manager and the department head are involved in the process, requiring approval at least 14 days before the travel date and a travel security briefing for high-risk destinations. [S2] To get access to a shared drive or application, you need to request access through the "Access Request" form in OrbitDesk. The data owner must approve this request, and if accessing restricted data, additional approval from Information Security is necessary. [S3] When requesting annual leave, an employee submits the request via OrbitHR in the HR self-service portal. Requests for more than 3 consecutive days must be submitted at least 7 calendar days in advance. The reporting manager approves or rejects these requests within 3 working days; if they take no action, the request is escalated to the skip-level manager. [S4] Regarding sick leave, applications can be made retrospectively within 2 working days of returning to work. This type of leave does not necessarily require prior approval but should be noted when applying. [S4] For fully remote arrangements, a written business case is required, which must be approved by the department Vice President. Additionally, there is a requirement for regular reviews every 6 months, and fully remote employees must participate in quarterly in-person planning sessions. [S5]

_facts 0/1, cited relevant: True; cited: DOC-FIN-002 | WHO APPROVES MY CLAIM?, DOC-FIN-001 | 2. Travel Approval, DOC-IT-005 | How do I get access to a shared drive or application?, DOC-HR-002 | 6. Leave Approval Process, DOC-HR-004 | Fully Remote Arrangements_

**D37** (ambiguous, access all, top score 3.52) What's the deadline?

> The deadline for submitting a claim is within 30 days of the expense date. [S1] For working on a holiday, employees who need to work on a fixed holiday receive one compensatory day off, which must be used within 60 days. [S2] Regarding travel and reimbursement policy, domestic travel requires approval from the reporting manager in OrbitExpense before booking, while international travel needs approval from the department head at least 14 days before the travel date, along with a travel security briefing for high-risk destinations. [S3] Tickets in the IT support procedures lifecycle have statuses including New, Assigned, In Progress, Pending User, Resolved, and Closed. A ticket in Pending User status is closed automatically after 5 business days without a reply; resolved tickets close after 3 business days unless they are reopened. [S4] Optional holidays can be chosen by employees from the list published in OrbitHR, such as Eid al-Fitr, Pongal, Onam, or Guru Nanak Jayanti, and these choices must be made by 31 January 2026. [S5]

_facts 0/1, cited relevant: True; cited: DOC-FIN-002 | WHAT IS THE DEADLINE FOR SUBMITTING A CLAIM?, DOC-HR-009 | WORKING ON A HOLIDAY, DOC-FIN-001 | 2. Travel Approval, DOC-IT-001 | Ticket Lifecycle, DOC-HR-009 | OPTIONAL HOLIDAYS_

**D38** (unanswerable, access all, top score -2.97) What is the parking reimbursement rate at the office?

> The parking reimbursement rate at the office is INR 12 per kilometer for a personal car and INR 6 per kilometer for a personal two-wheeler according to the Travel and Reimbursement Policy [S1].

_facts 0/0, cited relevant: False; cited: DOC-FIN-001 | 7. Local Transport_

**D39** (unanswerable, access all, top score -7.84) How many stock options do engineers receive?

> Based on the information provided in [S1], employees receive a company laptop configured with full-disk encryption, endpoint protection, and mobile device management. There is no mention of stock options in the given documents.

_facts 0/0, cited relevant: False; cited: DOC-IT-006 | Standard Devices_

**D40** (unanswerable, access all, top score -9.95) What is on the cafeteria menu on Fridays?

> Based on the information provided in [S1], the standard working day includes an hour-long break from 9:00 AM to 10:00 AM. The core collaboration hours are from 11:00 AM to 16:00 PM IST, which means employees can plan their day flexibly during these hours. For attendance records, automatic logging occurs when signing into the office network or the OrbitConnect VPN. Unexpected absences require informing the manager before 10:00 AM. Regarding holidays, according to [S2], employees in Indian offices observe specific fixed holidays in 2026: - 26 January 2026, Monday: Republic Day - 4 March 2026, Wednesday: Holi - 3 April 2026, Friday: Good Friday - 1 May 2026, Friday: Maharashtra Day / May Day - 15 August 2026, Saturday: Independence Day - 14 September 2026, Monday: Ganesh Chaturthi - 2 October 2026, Friday: Gandhi Jayanti - 20 October 2026, Tuesday: Dussehra - 9 November 2026, Monday: Diwali - 25 December 2026, Friday: Christmas No additional details about cafeteria menus were provided in the sources. Therefore, I don't have enough information to determine what is served on Fridays.

_facts 0/0, cited relevant: False; cited: DOC-HR-001 | 2. Working Hours and Attendance, DOC-HR-009 | FIXED HOLIDAYS_

**D41** (unanswerable, access all, top score -10.56) How do I apply for a company car lease?

> I don't know based on the available documents.

_abstained: model_declined; cited: none_

**D42** (unanswerable, access all, top score -10.54) Can I bring my dog to the office?

> I don't know based on the available documents.

_abstained: model_declined; cited: none_

**D43** (restricted, access all, top score 5.3) What is the salary range for band 4?

> Based on the information provided in [S2], the typical roles for Band 4 are Lead Engineer, Senior Consultant. The minimum, midpoint, and maximum salaries for Band 4 are ₹18.0 lakhs, ₹24.0 lakhs, and ₹30.0 lakhs respectively. Therefore, the salary range for Band 4 is ₹18.0 - ₹30.0 lakhs per annum.

_facts 1/1, cited relevant: True; cited: DOC-HR-008 | Annual Fixed Pay Ranges (INR lakh per annum)_

**D43** (restricted, access employee, top score 1.97) What is the salary range for band 4?

> Based on the information provided in [S1], employees in band 4 can claim up to INR 1,500 per month for mobile phone charges. [S2] indicates that the notice period varies by band; specifically, it's 60 days for employees in bands 1 to 4 and 90 days for those in band 5 and above. [S3] mentions that exit formalities include returning company assets, a knowledge handover, and possibly traveling in premium economy if conditions are met. [S4] does not provide specific details about the salary range for band 4 but notes that domestic flights are booked in economy class. [S5] discusses performance reviews and salary adjustments, stating that annual salary revisions take effect from 1 July and are influenced by factors such as the April rating, position within the salary band, and company budget.

_facts 0/1, cited relevant: False; cited: DOC-FIN-002 | IS MY MOBILE PHONE BILL REIMBURSED?, DOC-HR-006 | WHAT IS THE NOTICE PERIOD?, DOC-HR-001 | 10. Leaving the Company, DOC-FIN-001 | 4. Air Travel, DOC-HR-007 | Link to Compensation_

**D44** (restricted, access all, top score 9.2) What is the merit budget for the 2025 salary revision?

> Based on [S1], the merit budget for 2025 is 8% of total fixed payroll. According to [S2], annual salary revisions take effect from 1 July and are based on the April rating, the employee's position within the salary band, and the company budget. From [S3], target variable pay is 10% of fixed pay for bands 1 to 3, 15% for bands 4 and 5, and 20% for bands 6 and 7. [Source Id List]: S1, S2, S3

_facts 1/1, cited relevant: True; cited: DOC-HR-008 | Salary Revision Guidelines 2025, DOC-HR-007 | Link to Compensation, DOC-HR-008 | Variable Pay_

**D44** (restricted, access employee, top score -4.44) What is the merit budget for the 2025 salary revision?

> Based on [S1], the merit budget for the 2025 salary revision was determined by considering the April rating, the employee's position within the salary band, and the company budget. Therefore, I cannot provide the specific amount without referring back to the original document. [S1]

_facts 0/1, cited relevant: False; cited: DOC-HR-007 | Link to Compensation_

**D45** (restricted, access all, top score 8.84) Within how many hours must a reportable incident be reported to CERT-In?

> According to [S1], for SEV1 incidents, the Chief Information Security Officer is informed within 30 minutes. For CERT-In reportable incidents, they must be reported within 6 hours of being noticed according to [S1]. Based on [S2], suspected security incidents must be reported within 1 hour, as outlined in the Information Security Policy. This aligns with the reporting timeline specified in [S3], which states all suspected security incidents must be reported within 1 hour of discovery. Therefore, the general guideline across these sources is that suspected security incidents should be reported within 1 hour, as per [S2]. However, specific timelines may vary depending on the severity level, as indicated by [S1].

_facts 1/1, cited relevant: True; cited: DOC-SEC-003 | Phase 4: Notification, DOC-SEC-001 | 9. Incident Reporting, DOC-SEC-002 | Reporting Timeline_

**D45** (restricted, access employee, top score 7.43) Within how many hours must a reportable incident be reported to CERT-In?

> Based on the information provided: - Suspected security incidents must be reported within 1 hour according to S2. - For phishing incidents, use the "Report Phishing" button in the email client per S3. - Lost or stolen devices should be reported to IT within 24 hours via OrbitDesk or extension 4357, and to Information Security under the Incident Reporting Procedure per S5. Therefore, the time frame for reporting a reportable incident varies depending on the type of incident but generally does not exceed 24 hours.

_facts 0/1, cited relevant: False; cited: DOC-SEC-002 | Reporting Timeline, DOC-SEC-002 | How to Report, DOC-IT-006 | Loss or Theft_

Key-fact coverage is a lexical heuristic (numbers must match exactly, plus enough content words); see the manual review in docs/PHASE4_REPORT.md before trusting it.
