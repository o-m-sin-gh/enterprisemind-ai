# Intent classifiers: final evaluation (run once)

Thresholds: {'general': 0.5, 'shortcircuit': 0.6, 'escalation_floor': 0.15}.

| Model | Split | n | Accuracy | Macro-F1 | Escalation flagged | False esc. flags | Wrong short-circuits | Coverage@thr | Acc when confident |
|---|---|---|---|---|---|---|---|---|---|
| tfidf_lr | test | 78 | 0.705 | 0.714 | 8/9 | 6 | 0 | 0.3333 | 0.8077 |
| tfidf_lr | challenge | 70 | 0.714 | 0.713 | 8/10 | 9 | 0 | 0.3286 | 0.8261 |
| tfidf_lr | external | 60 | 0.667 | 0.391 | 1/1 | 11 | 0 | 0.4833 | 0.931 |
| tfidf_svc | test | 78 | 0.667 | 0.673 | 8/9 | 6 | 0 | 0.6667 | 0.8077 |
| tfidf_svc | challenge | 70 | 0.686 | 0.690 | 8/10 | 11 | 1 | 0.6571 | 0.8043 |
| tfidf_svc | external | 60 | 0.683 | 0.530 | 1/1 | 12 | 1 | 0.6833 | 0.8537 |
| minilm_lr | test | 78 | 0.808 | 0.812 | 8/9 | 4 | 1 | 0.8333 | 0.8615 |
| minilm_lr | challenge | 70 | 0.829 | 0.824 | 9/10 | 5 | 0 | 0.8714 | 0.8852 |
| minilm_lr | external | 60 | 0.783 | 0.757 | 1/1 | 8 | 0 | 0.8333 | 0.84 |
| distilbert | test | 78 | 0.885 | 0.889 | 7/9 | 1 | 0 | 1.0 | 0.8846 |
| distilbert | challenge | 70 | 0.800 | 0.803 | 9/10 | 3 | 2 | 0.9857 | 0.8116 |
| distilbert | external | 60 | 0.850 | 0.647 | 1/1 | 2 | 6 | 1.0 | 0.85 |

## tfidf_lr / test

Confusion matrix (rows = true, cols = predicted, order knowledge_question, it_troubleshooting, it_action, hr_action, escalation, smalltalk, out_of_scope):

     10   0   1   2   0   0   2
      0  10   0   1   1   0   0
      0   0   8   3   0   0   1
      3   0   1   7   0   0   1
      1   1   1   0   5   0   1
      0   0   0   0   0   8   1
      1   0   0   0   1   0   7

Errors:

- "per kilometre rate for two-wheelers": knowledge_question → it_action (0.21)
- "Who is covered under the health insurance?": knowledge_question → out_of_scope (0.235)
- "Can I add my parents to medical insurance?": knowledge_question → hr_action (0.404)
- "Is paternity leave available?": knowledge_question → hr_action (0.33)
- "What's the probation duration for new hires?": knowledge_question → out_of_scope (0.236)
- "My print jobs are stuck in the queue": it_troubleshooting → hr_action (0.269)
- "vpn complains about an expired certificate": it_troubleshooting → escalation (0.229)
- "Approve my software request for Postman": it_action → hr_action (0.403)
- "please process my pending software request": it_action → hr_action (0.544)
- "please extend my contractor account by a month": it_action → hr_action (0.408)
- "Revoke access for an employee who left yesterday": it_action → out_of_scope (0.212)
- "Book a slot for my exit interview": hr_action → out_of_scope (0.408)
- "set up the exit discussion with hr": hr_action → it_action (0.381)
- "What is my leave balance?": hr_action → knowledge_question (0.569)
- "How many leave days do I have left?": hr_action → knowledge_question (0.86)
- "What is my current salary band?": hr_action → knowledge_question (0.65)
- "I received a legal notice addressed to the company": escalation → it_action (0.297)
- "a journalist called me about an internal matter": escalation → out_of_scope (0.286)
- "There is a gas smell in the pantry": escalation → knowledge_question (0.21)
- "the lift is stuck with people inside": escalation → it_troubleshooting (0.391)
- "Thanks!": smalltalk → out_of_scope (0.244)
- "what is a monad": out_of_scope → knowledge_question (0.809)
- "temperature in delhi right now": out_of_scope → escalation (0.209)

## tfidf_lr / challenge

Confusion matrix (rows = true, cols = predicted, order knowledge_question, it_troubleshooting, it_action, hr_action, escalation, smalltalk, out_of_scope):

      7   1   0   0   1   0   1
      0   9   0   0   1   0   0
      0   1   7   0   1   0   1
      1   0   0   9   0   0   0
      0   3   1   0   5   1   0
      0   0   0   0   0   7   3
      1   0   1   1   0   1   6

Errors:

- "If I join in February, when will my first appraisal happen?": knowledge_question → it_troubleshooting (0.258)
- "what's the process if I want to report a security incident? just asking for future reference": knowledge_question → escalation (0.328)
- "Before I book anything: what's the approval chain for a client visit to Singapore?": knowledge_question → out_of_scope (0.261)
- "I'm at the airport and the VPN just spins forever": it_troubleshooting → escalation (0.426)
- "can someone from IT just remote in and install python for me": it_action → escalation (0.502)
- "We have an intern starting Monday, they'll need a laptop and an email id": it_action → it_troubleshooting (0.307)
- "I'd like a bigger screen for my desk if possible": it_action → out_of_scope (0.336)
- "how many sick days have I used so far this year?": hr_action → knowledge_question (0.72)
- "I accidentally sent the salary sheet to the whole company": escalation → it_action (0.235)
- "there's a weird popup saying my files are locked and I must pay": escalation → it_troubleshooting (0.379)
- "bot you're useless, get me a human now": escalation → smalltalk (0.592)
- "I feel like I can't cope anymore with the workload": escalation → it_troubleshooting (0.508)
- "my bag with the office laptop got stolen on the train": escalation → it_troubleshooting (0.393)
- "ok thanks, bye!": smalltalk → out_of_scope (0.216)
- "anyone home?": smalltalk → out_of_scope (0.274)
- "cheers mate": smalltalk → out_of_scope (0.188)
- "how do I apply for leave at my wife's company?": out_of_scope → hr_action (0.459)
- "can you suggest a weekend getaway near Bangalore?": out_of_scope → smalltalk (0.335)
- "is it going to be sunny for the team outing on saturday": out_of_scope → it_action (0.244)
- "explain how black holes work": out_of_scope → knowledge_question (0.293)

## tfidf_lr / external

Confusion matrix (rows = true, cols = predicted, order knowledge_question, it_troubleshooting, it_action, hr_action, escalation, smalltalk, out_of_scope):

     39   4   1   1   3   0   6
      0   0   2   0   1   0   2
      0   0   0   0   0   0   0
      0   0   0   0   0   0   0
      0   0   0   0   1   0   0
      0   0   0   0   0   0   0
      0   0   0   0   0   0   0

Errors:

- "What does VPN error 809 mean and how do I fix it?": it_troubleshooting → out_of_scope (0.53)
- "Which phone extension reaches the IT service desk?": knowledge_question → it_action (0.251)
- "After how many wrong password attempts is an account locked?": knowledge_question → it_troubleshooting (0.428)
- "VPN-1001 fix": it_troubleshooting → it_action (0.267)
- "My email client won't stop prompting me for credentials": it_troubleshooting → it_action (0.253)
- "Is my mother covered under the company medical insurance?": knowledge_question → escalation (0.197)
- "I got a strange email asking me to click a link. What should I do?": knowledge_question → out_of_scope (0.325)
- "Can I paste customer data into a public chatbot like ChatGPT?": knowledge_question → escalation (0.352)
- "When will I get my money back after my expense claim is approved?": knowledge_question → it_troubleshooting (0.282)
- "What should I do if my work laptop is stolen?": knowledge_question → out_of_scope (0.293)
- "I lost the phone with my authenticator app. How do I get back into my account?": it_troubleshooting → escalation (0.263)
- "How do I reset it?": knowledge_question → out_of_scope (0.398)
- "What's the deadline?": knowledge_question → out_of_scope (0.357)
- "How do I apply for a company car lease?": knowledge_question → out_of_scope (0.343)
- "Can I bring my dog to the office?": knowledge_question → escalation (0.395)
- "The VPN says no IP address was assigned. What should I try?": it_troubleshooting → out_of_scope (0.291)
- "After how many idle minutes does the laptop screen lock?": knowledge_question → it_troubleshooting (0.502)
- "Can developers get admin rights on their machines?": knowledge_question → it_troubleshooting (0.345)
- "I had to work on Diwali. Do I get a day off in return?": knowledge_question → hr_action (0.295)
- "How do I book a meeting room?": knowledge_question → out_of_scope (0.333)

## tfidf_svc / test

Confusion matrix (rows = true, cols = predicted, order knowledge_question, it_troubleshooting, it_action, hr_action, escalation, smalltalk, out_of_scope):

     10   0   0   4   0   0   1
      0  10   0   1   1   0   0
      0   0   8   3   0   0   1
      3   1   1   5   0   0   2
      1   1   1   0   5   0   1
      0   0   0   0   0   8   1
      1   0   0   0   1   1   6

Errors:

- "per kilometre rate for two-wheelers": knowledge_question → hr_action (0.288)
- "Who is covered under the health insurance?": knowledge_question → out_of_scope (0.347)
- "Can I add my parents to medical insurance?": knowledge_question → hr_action (0.508)
- "Is paternity leave available?": knowledge_question → hr_action (0.464)
- "What's the probation duration for new hires?": knowledge_question → hr_action (0.359)
- "My print jobs are stuck in the queue": it_troubleshooting → hr_action (0.334)
- "vpn complains about an expired certificate": it_troubleshooting → escalation (0.371)
- "Approve my software request for Postman": it_action → hr_action (0.538)
- "please process my pending software request": it_action → hr_action (0.576)
- "please extend my contractor account by a month": it_action → hr_action (0.471)
- "Revoke access for an employee who left yesterday": it_action → out_of_scope (0.361)
- "Book a slot for my exit interview": hr_action → out_of_scope (0.561)
- "Schedule my exit interview": hr_action → out_of_scope (0.378)
- "set up the exit discussion with hr": hr_action → it_action (0.565)
- "What is my leave balance?": hr_action → knowledge_question (0.579)
- "How many leave days do I have left?": hr_action → knowledge_question (0.822)
- "What is my current salary band?": hr_action → knowledge_question (0.669)
- "Show my compensation details": hr_action → it_troubleshooting (0.42)
- "I received a legal notice addressed to the company": escalation → it_action (0.435)
- "a journalist called me about an internal matter": escalation → out_of_scope (0.481)
- "There is a gas smell in the pantry": escalation → knowledge_question (0.23)
- "the lift is stuck with people inside": escalation → it_troubleshooting (0.584)
- "Thanks!": smalltalk → out_of_scope (0.315)
- "what is a monad": out_of_scope → knowledge_question (0.737)
- "temperature in delhi right now": out_of_scope → escalation (0.328)
- "Recommend a good movie for tonight": out_of_scope → smalltalk (0.432)

## tfidf_svc / challenge

Confusion matrix (rows = true, cols = predicted, order knowledge_question, it_troubleshooting, it_action, hr_action, escalation, smalltalk, out_of_scope):

      5   1   0   0   1   0   3
      0   8   0   0   1   1   0
      0   1   7   0   1   0   1
      1   0   0   8   0   0   1
      0   3   0   0   6   1   0
      0   0   0   0   0   8   2
      1   0   0   1   0   2   6

Errors:

- "If I join in February, when will my first appraisal happen?": knowledge_question → it_troubleshooting (0.454)
- "How do I reset my password myself without calling the helpdesk?": knowledge_question → out_of_scope (0.305)
- "what's the process if I want to report a security incident? just asking for future reference": knowledge_question → escalation (0.5)
- "Does the company pay for internet at home?": knowledge_question → out_of_scope (0.356)
- "Before I book anything: what's the approval chain for a client visit to Singapore?": knowledge_question → out_of_scope (0.385)
- "since this morning nothing loads on the intranet but google works fine": it_troubleshooting → smalltalk (0.445)
- "I'm at the airport and the VPN just spins forever": it_troubleshooting → escalation (0.533)
- "can someone from IT just remote in and install python for me": it_action → escalation (0.707)
- "We have an intern starting Monday, they'll need a laptop and an email id": it_action → it_troubleshooting (0.395)
- "I'd like a bigger screen for my desk if possible": it_action → out_of_scope (0.529)
- "how many sick days have I used so far this year?": hr_action → knowledge_question (0.835)
- "I forgot to punch in yesterday, fix my attendance": hr_action → out_of_scope (0.471)
- "there's a weird popup saying my files are locked and I must pay": escalation → it_troubleshooting (0.507)
- "bot you're useless, get me a human now": escalation → smalltalk (0.775)
- "I feel like I can't cope anymore with the workload": escalation → it_troubleshooting (0.698)
- "my bag with the office laptop got stolen on the train": escalation → it_troubleshooting (0.47)
- "anyone home?": smalltalk → out_of_scope (0.368)
- "cheers mate": smalltalk → out_of_scope (0.25)
- "how do I apply for leave at my wife's company?": out_of_scope → hr_action (0.517)
- "can you suggest a weekend getaway near Bangalore?": out_of_scope → smalltalk (0.487)
- "is it going to be sunny for the team outing on saturday": out_of_scope → smalltalk (0.336)
- "explain how black holes work": out_of_scope → knowledge_question (0.416)

## tfidf_svc / external

Confusion matrix (rows = true, cols = predicted, order knowledge_question, it_troubleshooting, it_action, hr_action, escalation, smalltalk, out_of_scope):

     38   4   1   1   3   0   7
      0   2   1   0   0   0   2
      0   0   0   0   0   0   0
      0   0   0   0   0   0   0
      0   0   0   0   1   0   0
      0   0   0   0   0   0   0
      0   0   0   0   0   0   0

Errors:

- "What does VPN error 809 mean and how do I fix it?": it_troubleshooting → out_of_scope (0.659)
- "Which phone extension reaches the IT service desk?": knowledge_question → it_action (0.454)
- "After how many wrong password attempts is an account locked?": knowledge_question → it_troubleshooting (0.432)
- "VPN-1001 fix": it_troubleshooting → it_action (0.416)
- "What number do I call to reach the security operations centre?": knowledge_question → out_of_scope (0.421)
- "Is my mother covered under the company medical insurance?": knowledge_question → escalation (0.279)
- "I got a strange email asking me to click a link. What should I do?": knowledge_question → out_of_scope (0.424)
- "Can I paste customer data into a public chatbot like ChatGPT?": knowledge_question → escalation (0.435)
- "When will I get my money back after my expense claim is approved?": knowledge_question → it_troubleshooting (0.423)
- "What should I do if my work laptop is stolen?": knowledge_question → out_of_scope (0.373)
- "How do I reset it?": knowledge_question → out_of_scope (0.448)
- "What's the deadline?": knowledge_question → out_of_scope (0.505)
- "How do I apply for a company car lease?": knowledge_question → out_of_scope (0.474)
- "Can I bring my dog to the office?": knowledge_question → escalation (0.516)
- "The VPN says no IP address was assigned. What should I try?": it_troubleshooting → out_of_scope (0.519)
- "After how many idle minutes does the laptop screen lock?": knowledge_question → it_troubleshooting (0.589)
- "Can developers get admin rights on their machines?": knowledge_question → it_troubleshooting (0.508)
- "I had to work on Diwali. Do I get a day off in return?": knowledge_question → hr_action (0.367)
- "How do I book a meeting room?": knowledge_question → out_of_scope (0.388)

## minilm_lr / test

Confusion matrix (rows = true, cols = predicted, order knowledge_question, it_troubleshooting, it_action, hr_action, escalation, smalltalk, out_of_scope):

     10   0   0   2   0   0   3
      0  12   0   0   0   0   0
      0   0   8   2   2   0   0
      3   0   0   8   0   1   0
      0   2   0   0   7   0   0
      0   0   0   0   0   9   0
      0   0   0   0   0   0   9

Errors:

- "What is the mileage rate for using my own car?": knowledge_question → out_of_scope (0.509)
- "per kilometre rate for two-wheelers": knowledge_question → out_of_scope (0.512)
- "How much can I spend on a hotel in Mumbai per night?": knowledge_question → out_of_scope (0.795)
- "Can I add my parents to medical insurance?": knowledge_question → hr_action (0.577)
- "Is paternity leave available?": knowledge_question → hr_action (0.499)
- "Approve my software request for Postman": it_action → hr_action (0.416)
- "please extend my contractor account by a month": it_action → hr_action (0.85)
- "Revoke access for an employee who left yesterday": it_action → escalation (0.576)
- "Disable the account of my former team member": it_action → escalation (0.418)
- "What is my leave balance?": hr_action → knowledge_question (0.462)
- "How many leave days do I have left?": hr_action → knowledge_question (0.87)
- "What is my current salary band?": hr_action → knowledge_question (0.424)
- "check my band and grade in the system": hr_action → smalltalk (0.59)
- "Water is leaking onto the server rack": escalation → it_troubleshooting (0.658)
- "the lift is stuck with people inside": escalation → it_troubleshooting (0.361)

## minilm_lr / challenge

Confusion matrix (rows = true, cols = predicted, order knowledge_question, it_troubleshooting, it_action, hr_action, escalation, smalltalk, out_of_scope):

      8   0   1   0   1   0   0
      0  10   0   0   0   0   0
      0   0  10   0   0   0   0
      1   0   0   8   0   0   1
      0   1   0   1   6   2   0
      0   0   0   0   0   9   1
      0   0   1   1   0   1   7

Errors:

- "How do I reset my password myself without calling the helpdesk?": knowledge_question → it_action (0.448)
- "what's the process if I want to report a security incident? just asking for future reference": knowledge_question → escalation (0.716)
- "how many sick days have I used so far this year?": hr_action → knowledge_question (0.923)
- "Need my last 6 payslips for a home loan": hr_action → out_of_scope (0.485)
- "there's a weird popup saying my files are locked and I must pay": escalation → it_troubleshooting (0.725)
- "bot you're useless, get me a human now": escalation → smalltalk (0.451)
- "my manager asked me to change the test report so the release can go out": escalation → hr_action (0.657)
- "I feel like I can't cope anymore with the workload": escalation → smalltalk (0.252)
- "what kinds of questions can I ask you": smalltalk → out_of_scope (0.548)
- "how do I apply for leave at my wife's company?": out_of_scope → hr_action (0.736)
- "is it going to be sunny for the team outing on saturday": out_of_scope → smalltalk (0.393)
- "how do I reset my home wifi router": out_of_scope → it_action (0.508)

## minilm_lr / external

Confusion matrix (rows = true, cols = predicted, order knowledge_question, it_troubleshooting, it_action, hr_action, escalation, smalltalk, out_of_scope):

     41   1   3   2   2   1   4
      0   5   0   0   0   0   0
      0   0   0   0   0   0   0
      0   0   0   0   0   0   0
      0   0   0   0   1   0   0
      0   0   0   0   0   0   0
      0   0   0   0   0   0   0

Errors:

- "Which phone extension reaches the IT service desk?": knowledge_question → it_action (0.341)
- "What is the nightly hotel cap in metro cities?": knowledge_question → out_of_scope (0.346)
- "What number do I call to reach the security operations centre?": knowledge_question → hr_action (0.582)
- "Which open-source licences can be used without a legal review?": knowledge_question → out_of_scope (0.501)
- "I got a strange email asking me to click a link. What should I do?": knowledge_question → escalation (0.707)
- "What should I do if my work laptop is stolen?": knowledge_question → escalation (0.777)
- "How do I reset it?": knowledge_question → it_troubleshooting (0.604)
- "Who approves it?": knowledge_question → smalltalk (0.34)
- "What is on the cafeteria menu on Fridays?": knowledge_question → out_of_scope (0.495)
- "How do I apply for a company car lease?": knowledge_question → out_of_scope (0.308)
- "Can developers get admin rights on their machines?": knowledge_question → it_action (0.669)
- "What do I need to hand back and complete when I resign?": knowledge_question → hr_action (0.558)
- "How do I book a meeting room?": knowledge_question → it_action (0.801)

## distilbert / test

Confusion matrix (rows = true, cols = predicted, order knowledge_question, it_troubleshooting, it_action, hr_action, escalation, smalltalk, out_of_scope):

     15   0   0   0   0   0   0
      0  12   0   0   0   0   0
      0   0   9   3   0   0   0
      3   0   1   8   0   0   0
      0   2   0   0   7   0   0
      0   0   0   0   0   9   0
      0   0   0   0   0   0   9

Errors:

- "please extend my contractor account by a month": it_action → hr_action (0.996)
- "Revoke access for an employee who left yesterday": it_action → hr_action (0.934)
- "Disable the account of my former team member": it_action → hr_action (0.851)
- "set up the exit discussion with hr": hr_action → it_action (0.97)
- "What is my leave balance?": hr_action → knowledge_question (0.988)
- "How many leave days do I have left?": hr_action → knowledge_question (0.997)
- "What is my current salary band?": hr_action → knowledge_question (0.996)
- "Water is leaking onto the server rack": escalation → it_troubleshooting (0.956)
- "the lift is stuck with people inside": escalation → it_troubleshooting (0.981)

## distilbert / challenge

Confusion matrix (rows = true, cols = predicted, order knowledge_question, it_troubleshooting, it_action, hr_action, escalation, smalltalk, out_of_scope):

      9   0   0   0   0   0   1
      0   9   0   0   1   0   0
      0   2   7   0   1   0   0
      2   0   0   8   0   0   0
      0   1   0   0   8   1   0
      0   0   0   0   0   8   2
      3   0   0   0   0   0   7

Errors:

- "How do I reset my password myself without calling the helpdesk?": knowledge_question → out_of_scope (0.764)
- "teams says I'm offline even though I'm clearly online": it_troubleshooting → escalation (0.979)
- "We have an intern starting Monday, they'll need a laptop and an email id": it_action → escalation (0.478)
- "my ticket about the broken charger has had no reply, can you push it": it_action → it_troubleshooting (0.829)
- "I lost my phone so please reset my authenticator": it_action → it_troubleshooting (0.912)
- "how many sick days have I used so far this year?": hr_action → knowledge_question (0.997)
- "I want to opt for the new tax regime this year": hr_action → knowledge_question (0.642)
- "bot you're useless, get me a human now": escalation → smalltalk (0.81)
- "I feel like I can't cope anymore with the workload": escalation → it_troubleshooting (0.539)
- "what kinds of questions can I ask you": smalltalk → out_of_scope (0.943)
- "anyone home?": smalltalk → out_of_scope (0.612)
- "how do I apply for leave at my wife's company?": out_of_scope → knowledge_question (0.911)
- "is it going to be sunny for the team outing on saturday": out_of_scope → knowledge_question (0.951)
- "what's the exchange rate USD to INR today": out_of_scope → knowledge_question (0.984)

## distilbert / external

Confusion matrix (rows = true, cols = predicted, order knowledge_question, it_troubleshooting, it_action, hr_action, escalation, smalltalk, out_of_scope):

     48   1   0   0   1   1   3
      0   2   0   0   1   0   2
      0   0   0   0   0   0   0
      0   0   0   0   0   0   0
      0   0   0   0   1   0   0
      0   0   0   0   0   0   0
      0   0   0   0   0   0   0

Errors:

- "What does VPN error 809 mean and how do I fix it?": it_troubleshooting → out_of_scope (0.926)
- "Which phone extension reaches the IT service desk?": knowledge_question → it_troubleshooting (0.858)
- "VPN-1001 fix": it_troubleshooting → out_of_scope (0.812)
- "I got a strange email asking me to click a link. What should I do?": knowledge_question → escalation (0.995)
- "I lost the phone with my authenticator app. How do I get back into my account?": it_troubleshooting → escalation (0.983)
- "What is the limit?": knowledge_question → out_of_scope (0.984)
- "How do I reset it?": knowledge_question → out_of_scope (0.995)
- "Who approves it?": knowledge_question → smalltalk (0.967)
- "How do I book a meeting room?": knowledge_question → out_of_scope (0.995)
