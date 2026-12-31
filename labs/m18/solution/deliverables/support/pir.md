# Post-incident review

## Impact
The tickets listed by the affected command, which were shown a draft from a copy older than the limit. The list is made from the assist spans in the trace file: a ticket is affected when a draft was offered and the copy it came from was older than the limit. The sync was refused for about three hours. No customer data left the sandbox.

## What is known
The sync was refused by the ticketing system's rate limit on the list read. The page kept working from saved copies and offered drafts from copies older than the limit. Analysts caught the first ones by reading the ticket.

## What is not known
Whether any reply went out from an affected draft. The traces record what the page showed, not what an analyst sent.

## Timeline
The sync run failed with four list reads that answered 429. After that the page offered drafts from copies older than 60 minutes. Generation was switched off. The list read recovered, a full sync confirmed every copy, and generation was switched on. The command that prints the timeline reads the trace file.

## Contributing causes
The health check asks whether the page is up and not whether the data is current. The page had no rule about the age of a copy. Two alerts stayed quiet because availability and latency were good; the stale-data alert fired.

## Owner
Kenji owns the follow-ups: raise the list-read limit with the vendor or read fewer pages (this week), make the health check ask how old the oldest copy is (next release), and send the stale-data alert to the on-call person (after the pilot). Dmitri does the first one.

## Regression test
app/tests/test_incident_rules.py::test_a_copy_one_minute_over_the_limit_is_refused fails on the old behaviour and passes on the new.

## Next update time
The follow-ups are reviewed at the next weekly check-in.
