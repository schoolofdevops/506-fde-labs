# Environment record

## System of record
The customer's ticketing system. The page keeps no copy of any ticket: it reads each ticket from the ticketing API (the sandbox on port 8610) every time a page is opened. The ticket history in the lab database is a frozen export and this page does not read it.

## Deployment owner
Kenji, IT administrator at Corvane Software, owns the virtual machine the page runs on. The contractor who wrote it has left. Nobody has yet agreed who answers when it breaks, so that is an open question for the pilot agreement.

## Credentials
- `TICKETING_API_TOKEN`: the bearer token the page sends to the ticketing API. It is a sandbox token issued by Kenji's team. It lives in the environment or in `app/.env`, which is never committed. The file `app/.env.example` holds a placeholder only.
- No other secret is used by the code. `DATABASE_URL` is in `app/.env.example` but nothing reads it.

## Network dependencies
- The page listens on port 8600.
- It calls the ticketing API at `http://127.0.0.1:8610` over plain HTTP in the lab. The real address and whether it uses TLS must be confirmed with Kenji.
- It calls nothing else: no database, no model, no internet.

## Trust boundaries
- Caller
- Application host
- Ticketing system
