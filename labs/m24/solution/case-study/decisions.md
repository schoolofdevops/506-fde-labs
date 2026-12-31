# Decision log

One entry for each choice: what was decided, why, and the file in this repository that shows it. The reasons are yours to write.

## D1
Decision: The weekly reorder: which parts to order, how many, and whether to pay to rush one.
Why: Imran said the weekly reorder is where one missed part costs the plant the most, so it is the decision worth improving first.
Evidence: evidence/acceptance-test.md

## D2
Decision: Every quantity is counted in pieces (each), the way the warehouse counts.
Why: The supplier sheet counts cases and the warehouse counts pieces, so every quantity must be converted before the two can be compared.
Evidence: evidence/acceptance-test.md

## D3
Decision: Reuse this component: The reader and the profile file of the Corvane connector, with the contract tests run for the new source.
Why: The reader already passed the six contract tests for two sources, so a third source needed one new profile file and no new code.
Evidence: evidence/plan-12h.md

## D4
Decision: State where reuse stops: The canonical record carries no quantity and no unit, so cases on the supplier sheet and pieces in the warehouse never meet inside the connector; the conversion is new work.
Why: A reader who finds the limit alone will doubt the rest, so the case study states it first, with the count.
Evidence: evidence/limits.txt
