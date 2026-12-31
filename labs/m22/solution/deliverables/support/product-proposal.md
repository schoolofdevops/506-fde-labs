# Product proposal

## Problem

Each new source costs a rewrite of the connector's names. Reading the carrier feed with the connector as it was written for Corvane held back 107 of 107 records, because the field names, the id form, the status words and the time format were Corvane's: 4 of 12 contract cases failed before the mapping function read the profile (8 of 12 passed, all of them for Corvane or for the page walk and the retry). With a profile for each source and the same code, 12 of 12 cases pass. Of 26 connector settings, 17 differ between the two sources (counted by `uv run python -m app.reuse inventory`). The reproduction is `uv run pytest app/tests/test_connector_contract.py` run before and after the function is written.

## Who else has it

Two sources are known: Corvane's ticketing system and the carrier feed of the practice pack. That is two cases, and the rule of three says to ask for a third before committing to a product feature. No other customer's data is in this engagement, so it is not known whether other customers have this problem; this proposal does not say that they do. What would settle it: a count, from the next engagement's first week, of settings it had to change. The recorded friction counts are from one observation of 3 analysts on 7 tickets (12 of 21 sessions got no draft, 2 of 5 opened drafts were discarded) and say nothing about the connector.

## Smallest reusable change

Make the profile file and the contract tests part of the connector: one small file per source, one reader that takes the question and the retry numbers from it, and the six contract tests that every source must pass. Leave the stored table, the notes and the evidence panel alone.

## What stays customer-specific

The stored table (it pins the TKT-NNNNN id and needs a customer), the evidence panel (built on Corvane's plans and articles) and writing a note back (the carrier API has no notes route) stay out of the product. The carrier has no time filter, so reading only what changed is a platform gap that a profile cannot close.

## Cost of not doing it

For the next source, the 17 settings that differ have to be found by reading the connector, the mapping and the validation are rewritten, and nothing says when the rewrite is complete. The lab measured the 4 failing cases and the 17 differing settings; it did not measure engineering time, so no figure for time or money is given here.

## Owner

Dmitri

## Review date

2027-02-15, when the next engagement has used the profile: the count to check is how many of the 26 settings it had to change.
