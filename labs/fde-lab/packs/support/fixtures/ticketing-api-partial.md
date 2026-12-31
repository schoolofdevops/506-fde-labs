# Ticketing API: sandbox notes (partial)

Handed over by the customer's IT team. It was written by the previous engineer from memory and has not been
checked against the running service. It is partial: it covers reading tickets only. All data behind this API is
synthetic.

## Basics

- Base URL (sandbox): `http://127.0.0.1:8610`
- Every call under `/tickets` needs the header `Authorization: Bearer <token>`. The sandbox token is issued by the customer's IT administrator.
- Answers are JSON. Timestamps are UTC, ISO 8601, ending in `Z`.
- Send an `X-Correlation-ID` header if you have one. The API logs it and sends it back.

## `GET /health`

No token needed. Returns `{"status": "ok", "as_of": "<timestamp>"}`.

## `GET /tickets`

Lists tickets, oldest id first, without their events.

| Parameter | Meaning |
|---|---|
| `limit` | Tickets per page. Default 20, maximum 500. |
| `cursor` | The `next_cursor` value from the previous page. Leave it out for the first page. |

Returns `{"items": [...], "next_cursor": "<cursor or null>"}`. When `next_cursor` is `null` there are no more pages.

## `GET /tickets/{ticket_id}`

Returns one ticket with its events.

| Field | Meaning |
|---|---|
| `id` | Ticket id, for example `TKT-48213` |
| `customer` | Customer id, for example `CUS-1042` |
| `subject` | The title the customer wrote |
| `category` | One of `data_export`, `login_access`, `billing`, `integrations`, `how_to`, `bug_report`, `feature_request` |
| `status` | One of `new`, `open`, `pending_customer`, `resolved`, `closed` |
| `created_at` | When the ticket arrived |
| `updated_at` | When the ticket last changed |
| `events` | The ticket's history, oldest first |

Each event has `event_id`, `ts`, `kind` (`status_change`, `handoff` or `reopen`), `from_value` and `to_value`.

## Errors

| Status | Body | When |
|---|---|---|
| 400 | `{"error": "bad_cursor"}` | the `cursor` value is not one the API gave you |
| 401 | `{"error": "unauthorized"}` | the token is missing or wrong |
| 404 | `{"error": "not_found"}` | no ticket has that id |

## Not covered here

Writing notes to a ticket, production access and the customer's other systems.
