# Recovery update

## Impact
The tickets listed by the affected command were shown a draft from a copy older than 60 minutes. The list and the age of each copy are in the trace file under the correlation ids the command prints. Analysts still had the evidence panel throughout.

## What is known
The ticketing system started answering 429 to the list read our sync uses, so every scheduled sync failed after its retries and no copy was refreshed. The page kept answering, so availability and the health check looked normal. The list read answers again. A full sync read every ticket and the oldest saved copy is now younger than the limit. Drafts are back on, from current copies. The page now refuses a draft from a copy older than 60 minutes and shows the evidence only.

## What is not known
Whether the vendor's limit on the list read will be raised, and how often it will be reached again.

## Next update time
The review is shared tomorrow. Kenji owns the sync schedule and the request to raise the vendor limit. Dmitri owns the regression test.
