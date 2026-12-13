# Intent classifiers: dev comparison

Train 1170 utterances (seeds + train-only augmentation), dev 78 (natural, unaugmented, disjoint paraphrase groups).

| Model | Accuracy | Macro-F1 | ECE | Per-query latency (median ms) | Train s |
|---|---|---|---|---|---|
| distilbert | 0.833 | 0.810 | 0.118 | 14.49 | 248.2 |
| tfidf_lr | 0.744 | 0.719 | 0.310 | 1.49 | 5.3 |
| tfidf_svc | 0.731 | 0.709 | 0.178 | 3.94 | 1.5 |
| minilm_lr | 0.833 | 0.823 | 0.139 | 6.49 | 12.7 |

## distilbert

| Class | P | R | F1 | n |
|---|---|---|---|---|
| knowledge_question | 0.938 | 1.0 | 0.968 | 15 |
| it_troubleshooting | 0.667 | 1.0 | 0.8 | 12 |
| it_action | 0.875 | 0.583 | 0.7 | 12 |
| hr_action | 0.733 | 0.917 | 0.815 | 12 |
| escalation | 1.0 | 0.333 | 0.5 | 9 |
| smalltalk | 1.0 | 0.889 | 0.941 | 9 |
| out_of_scope | 0.9 | 1.0 | 0.947 | 9 |

Errors:

- "I'd like to request an external monitor": it_action → it_troubleshooting (0.696)
- "please order a replacement machine, mine is 5 years old": it_action → hr_action (0.894)
- "Reset my MFA, I lost my phone": it_action → it_troubleshooting (0.534)
- "I need VS Code installed": it_action → it_troubleshooting (0.955)
- "can you get vscode set up on my machine": it_action → it_troubleshooting (0.716)
- "Download my payslip for October": hr_action → it_action (0.951)
- "I've been unpaid for two months, I need this resolved urgently": escalation → hr_action (0.776)
- "payroll missed my salary and rent is due": escalation → hr_action (0.92)
- "Connect me to an HR person please": escalation → hr_action (0.66)
- "can I speak to a real person instead of a bot": escalation → knowledge_question (0.945)
- "Ransomware message on my screen": escalation → it_troubleshooting (0.983)
- "my laptop shows a pay bitcoin to unlock message": escalation → it_troubleshooting (0.988)
- "Have a nice weekend": smalltalk → out_of_scope (0.967)

## tfidf_lr

| Class | P | R | F1 | n |
|---|---|---|---|---|
| knowledge_question | 0.812 | 0.867 | 0.839 | 15 |
| it_troubleshooting | 0.688 | 0.917 | 0.786 | 12 |
| it_action | 0.636 | 0.583 | 0.609 | 12 |
| hr_action | 0.769 | 0.833 | 0.8 | 12 |
| escalation | 0.75 | 0.333 | 0.462 | 9 |
| smalltalk | 0.9 | 1.0 | 0.947 | 9 |
| out_of_scope | 0.625 | 0.556 | 0.588 | 9 |

Errors:

- "What should new joiners complete in their first month?": knowledge_question → out_of_scope (0.378)
- "mandatory training for new employees": knowledge_question → hr_action (0.288)
- "Outlook keeps asking for my password": it_troubleshooting → escalation (0.248)
- "Order a second monitor for me": it_action → out_of_scope (0.294)
- "I'd like to request an external monitor": it_action → hr_action (0.351)
- "please send me a docking station and monitor": it_action → it_troubleshooting (0.302)
- "please order a replacement machine, mine is 5 years old": it_action → out_of_scope (0.284)
- "I need VS Code installed": it_action → it_troubleshooting (0.185)
- "refer a candidate for the backend role": hr_action → it_action (0.487)
- "I need to approve Priya's leave": hr_action → knowledge_question (0.27)
- "My salary has not been paid this month and nobody responds": escalation → it_troubleshooting (0.312)
- "payroll missed my salary and rent is due": escalation → hr_action (0.368)
- "Connect me to an HR person please": escalation → it_action (0.3)
- "Ransomware message on my screen": escalation → it_troubleshooting (0.452)
- "All my files got encrypted and there's a ransom note": escalation → it_troubleshooting (0.272)
- "my laptop shows a pay bitcoin to unlock message": escalation → it_action (0.37)
- "Give me a recipe for butter chicken": out_of_scope → it_action (0.488)
- "Who is the richest person in the world?": out_of_scope → knowledge_question (0.379)
- "what happened in the elections": out_of_scope → knowledge_question (0.351)
- "who built the taj mahal": out_of_scope → smalltalk (0.273)

## tfidf_svc

| Class | P | R | F1 | n |
|---|---|---|---|---|
| knowledge_question | 0.867 | 0.867 | 0.867 | 15 |
| it_troubleshooting | 0.706 | 1.0 | 0.828 | 12 |
| it_action | 0.667 | 0.5 | 0.571 | 12 |
| hr_action | 0.692 | 0.75 | 0.72 | 12 |
| escalation | 0.667 | 0.444 | 0.533 | 9 |
| smalltalk | 0.889 | 0.889 | 0.889 | 9 |
| out_of_scope | 0.556 | 0.556 | 0.556 | 9 |

Errors:

- "What should new joiners complete in their first month?": knowledge_question → out_of_scope (0.632)
- "mandatory training for new employees": knowledge_question → hr_action (0.45)
- "Order a second monitor for me": it_action → out_of_scope (0.428)
- "I'd like to request an external monitor": it_action → hr_action (0.42)
- "please send me a docking station and monitor": it_action → it_troubleshooting (0.47)
- "please order a replacement machine, mine is 5 years old": it_action → out_of_scope (0.514)
- "Please install Visual Studio Code on my laptop": it_action → it_troubleshooting (0.513)
- "I need VS Code installed": it_action → escalation (0.239)
- "Request a referral bonus for my friend who joined": hr_action → out_of_scope (0.462)
- "refer a candidate for the backend role": hr_action → it_action (0.666)
- "I need to approve Priya's leave": hr_action → escalation (0.392)
- "My salary has not been paid this month and nobody responds": escalation → it_troubleshooting (0.4)
- "payroll missed my salary and rent is due": escalation → hr_action (0.453)
- "Connect me to an HR person please": escalation → it_action (0.357)
- "Ransomware message on my screen": escalation → it_troubleshooting (0.593)
- "my laptop shows a pay bitcoin to unlock message": escalation → it_troubleshooting (0.508)
- "take care": smalltalk → hr_action (0.346)
- "Give me a recipe for butter chicken": out_of_scope → it_action (0.668)
- "Who is the richest person in the world?": out_of_scope → knowledge_question (0.487)
- "what happened in the elections": out_of_scope → knowledge_question (0.444)
- "who built the taj mahal": out_of_scope → smalltalk (0.506)

## minilm_lr

| Class | P | R | F1 | n |
|---|---|---|---|---|
| knowledge_question | 1.0 | 0.867 | 0.929 | 15 |
| it_troubleshooting | 0.857 | 1.0 | 0.923 | 12 |
| it_action | 0.769 | 0.833 | 0.8 | 12 |
| hr_action | 0.75 | 0.75 | 0.75 | 12 |
| escalation | 0.5 | 0.444 | 0.471 | 9 |
| smalltalk | 1.0 | 1.0 | 1.0 | 9 |
| out_of_scope | 0.889 | 0.889 | 0.889 | 9 |

Errors:

- "Which open-source licences are allowed?": knowledge_question → out_of_scope (0.461)
- "open source licence policy for engineering": knowledge_question → it_action (0.674)
- "please order a replacement machine, mine is 5 years old": it_action → escalation (0.395)
- "Reset my MFA, I lost my phone": it_action → it_troubleshooting (0.301)
- "Submit an employee referral": hr_action → escalation (0.525)
- "refer a candidate for the backend role": hr_action → escalation (0.302)
- "Download my payslip for October": hr_action → it_action (0.67)
- "My salary has not been paid this month and nobody responds": escalation → hr_action (0.529)
- "I've been unpaid for two months, I need this resolved urgently": escalation → it_action (0.482)
- "payroll missed my salary and rent is due": escalation → hr_action (0.594)
- "Connect me to an HR person please": escalation → hr_action (0.641)
- "my laptop shows a pay bitcoin to unlock message": escalation → it_troubleshooting (0.823)
- "what happened in the elections": out_of_scope → escalation (0.288)
