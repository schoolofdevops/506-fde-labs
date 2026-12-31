# Gaps in the ticketing API notes

## Page size
The notes say the maximum page size is 500. The API stops at 50. The call `GET /tickets?limit=500` returns 50 tickets and a `next_cursor`, so a connector that trusts the notes would believe it had read everything after one call.

## Field name
The notes say a ticket has `updated_at`. The API sends `modified_at` and no `updated_at`. The call `GET /tickets/TKT-48213` shows it. A connector that reads `updated_at` would get nothing, or fail.

## Error response
The notes list 400, 401 and 404. They never mention 429. With the throttle switched on, the API answers 429 with the body `rate_limited` and a `Retry-After: 1` header. A connector needs to wait and try again, not fail.
