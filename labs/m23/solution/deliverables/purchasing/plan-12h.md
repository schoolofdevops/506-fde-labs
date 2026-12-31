# Twelve-hour plan

## Hours against tasks

| Hours | Block | Task | Planned |
|---|---|---|---|
| 1-2 | Interview the buyer, choose a decision, agree the acceptance test | Interview Imran, choose the weekly reorder, agree the acceptance test with Dmitri | 2 |
| 3-6 | Reconcile the records, build a baseline, first demo | Read the ERP with the reused reader, convert cases to pieces, build a reorder baseline and show it on last month | 4 |
| 7-9 | A changed supplier feed and a limit on sending data outside | Adapt the profile to the changed feed, keep supplier prices on the network, list what is still unsafe | 3 |
| 10-11 | Deploy to the sandbox, show recovery, hand a routine task to the buyer | Deploy to the sandbox, show recovery from a failed feed, hand the weekly check to Imran | 2 |
| 12 | Defend the recommendation | Defend the recommendation and say what another week would change | 1 |

## Reused component
The reader and the profile file of the Corvane connector, with the contract tests run for the new source.

## Where reuse stops
The canonical record carries no quantity and no unit, so cases on the supplier sheet and pieces in the warehouse never meet inside the connector; the conversion is new work.
