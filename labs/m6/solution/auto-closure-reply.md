# Reply to a request for automatic closure

## What was asked
Let the agent close the easy tickets by itself during the pilot.

## Evidence needed
- A baseline: how many tickets are closed today without a person, and how many of those reopen. We have none, and bug reports reopen 29.8% of the time even with a person.
- A list of which ticket types are "easy", agreed with Tomas, with the reopen rate for each.
- Results from the panel and from drafting: how often analysts accept a draft unchanged.
- A cost for a wrong closure, agreed with Anjali, because a closed ticket the customer did not agree to is a customer who writes again.

## Permissions needed
- Write access to production tickets for a named service account. This week there is only a sandbox and a read-only export.
- Farah's sign-off that restricted runbooks and records cannot reach a reply.
- An approval step and a way to roll back a closure, owned by Kenji.

## What we do meanwhile
Run the evidence panel on data export tickets and measure. If the numbers and the access exist after that, we propose a small closure trial on one ticket type, with a person approving each closure first.
