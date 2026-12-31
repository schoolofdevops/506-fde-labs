# System design review

## When the ERP changes an answer
I read the answer through one small reader in app/exercise/orders.py and keep a test for each version of the answer, because a changed field then fails a test in my build and not a report at the customer. The risk is a change nobody tests, so I would also compare the field names against the profile on every read.

## Where reuse stops
The reader and the profile file carry over to a new source, and the stored table and the evidence panel do not, since they were written for one customer. I counted the fields that do not reach the canonical record, and the tests in app/tests/test_exercise_orders.py show what any new source has to pass. If I hid that, the next engagement would trust a field that is not carried.

## When the ERP is down
The page must still answer, so the last good read is shown with its time and a plain note that it is stale. I chose that instead of an error page because a buyer still needs the list in the morning, and the risk is that someone acts on old numbers, which is why the time is on the screen.

## A second plant
I would copy the profile, not the reader, and run the same contract tests against the new plant's answers before anyone depends on them. I chose that because two plants may differ, and if the contract tests fail I learn it on day one and not at go-live.
