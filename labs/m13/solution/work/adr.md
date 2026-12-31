# Architecture decision record

## Context
Corvane's architecture review board has ruled that no ticket text and no customer detail may be sent to a model service outside Corvane's network until it has seen a written decision. The rule covers every path that asks a model, not only the ticket page. It does not cover the ticketing system, which the application already reads from inside the same network.

## Options
- Vendor-hosted: the application and the model run at Quillstone. Quillstone's staff hold the data. Corvane's tickets leave its network. The board's rule rules this out for now.
- Customer-cloud: the application and the model run in Corvane's own cloud account. Corvane holds the data and operates it. Model calls stay inside the account.
- Restricted-network: the application runs inside Corvane's network with no outside route. The model is either an endpoint inside the network or no model at all.

## Decision
Run the application as restricted-network. Set EXTERNAL_MODEL_CALLS to off and keep MODEL_ALLOWED_HOSTS on the local list. In our own run the model-chosen lookup path sent 3 requests to the model endpoint while the switch was off, because only the page obeyed it. After the guard was added to the model client, the same command sent 0. The page still shows the ticket, the plan and the article version in force.

## Consequences
Corvane keeps every ticket inside its network and the board's rule is met on every path that asks a model. Analysts get no drafts and no classification while the switch is off; they work from the evidence panel as before. Not built yet: sign-in (callers are trusted by header), a mapping from Corvane's groups to roles, a retention period, and a time-limited way for Quillstone staff to get in. Each has an owner on the Corvane side and a date to be agreed with Farah.

## Fallback
With no model allowed, the page shows the evidence panel and says Assist is switched off, and the command line answers from the fixed workflow. Model calls come back when the board approves a model endpoint inside the network: add its host to MODEL_ALLOWED_HOSTS, turn EXTERNAL_MODEL_CALLS on, and run the same count again.
