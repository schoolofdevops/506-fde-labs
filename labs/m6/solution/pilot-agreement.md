# Pilot agreement: evidence panel for data export tickets

All names and figures are synthetic.

## Scope
Quillstone builds an evidence panel for support analysts at Corvane. For one ticket it shows the customer record, the matching runbook and the last similar resolution on one page. It covers only the data export category (1,508 of the 6,200 tickets in October). It runs on the sandbox copy and the read-only ticket export, for two weeks, with Tomas and two other analysts. The panel only reads. It writes nothing to a ticket.

## Exclusions
- No drafting of replies in this agreement. It is the next step if the panel works.
- No resolving, closing or changing of any ticket, by a person or by software.
- No login access, billing, integrations or bug report tickets.
- No connection to the production ticket system.
- No second ticket system. Dmitri keeps the connector boundary clean for the other customer, but builds nothing for them here.

## Access dependencies
- Kenji: the sandbox copy that accepts writes, and the read-only ticket export. Both exist this week.
- Farah: the access request for any production read. Until she signs it, we use the export only.
- Farah: a rule that restricted runbooks and customer records are filtered out before the panel can retrieve them.
- If the export is late, we work from the October copy and say so on every screen.

## Success criteria
- The median time to gather evidence for a data export ticket falls from 18 minutes (October, measured in module 5) to 9 minutes or less.
- Tomas times 30 tickets with the panel and 30 without it, from the same week, and writes down both medians.
- No restricted document appears in the panel for an analyst who may not see it: zero cases.
- Two of three analysts say they would keep using it.

## Escalation
- Anjali decides on scope changes and on whether to continue.
- Dmitri is the first call for anything about the product or the connector.
- Kenji is the first call when the sandbox or the export is down.
- Farah is called at once if a restricted record is shown.

## Stop conditions
- A restricted record or customer detail is shown to someone who may not see it. We stop the same day.
- The panel shows a wrong runbook for more than 3 of the 30 timed tickets.
- The sandbox or the export is not available for 3 working days in a row.
- Anjali asks us to stop.

## Commitment type
proof_of_value
