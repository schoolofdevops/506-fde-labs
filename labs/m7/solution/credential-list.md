# Credential list

## Credentials

| name | used in code | owner | where it lives |
|---|---|---|---|
| TICKETING_API_TOKEN | yes | Kenji, IT administrator at Corvane Software, whose team issued the sandbox token | `app/.env` on the host, never committed; `app/.env.example` holds a placeholder |
| DATABASE_URL | no | Quillstone, for the lab database (a local value for synthetic data) | `app/.env.example` only; no code reads it |

## What to do about each

- TICKETING_API_TOKEN: keep. Ask Kenji for the date it expires and how to rotate it. Ask for a read-only production token only after the pilot agreement says so.
- DATABASE_URL: remove it from the example file, or ask the previous engineer why it is there. Do not leave a password for a feature that does not exist.
