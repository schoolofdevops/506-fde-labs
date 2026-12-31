# Architecture review answers

## Identity
The caller is named by two request headers and trusted as given. There is no sign-in. Sign-in against Corvane's directory is not built; until it is, the application must sit behind Corvane's own gateway.

## Role mapping
Four roles exist (analyst, support lead, admin, security reviewer), fixed in one file. Only a support lead can approve a note. A mapping from Corvane's directory groups to these roles is not built.

## Data movement
To the ticketing system: the ticket id, and a note body after an approval. To a model endpoint: the ticket id and subject and the evidence fields. Model calls may go only to the hosts on MODEL_ALLOWED_HOSTS, which is this machine unless the customer adds one.

## Retention
No setting holds a retention period and nothing removes rows by age. Deleting one customer's data on request is not built. Retention for tickets, notes and audit records must be agreed before production.

## Model access
Model calls are off when EXTERNAL_MODEL_CALLS is off, for every path, and are refused for any host not on the list. The switch is a row in a table changed from the command line. It records who changed it.

## Secrets
The ticketing token and the model key are read from the environment or a local file. Both are placeholders in the lab. A secret store is not built.

## Support access
No account exists for Quillstone staff. What the application did is in its log and in the audit table. A time-limited way for the vendor to get in during an incident is not built.
