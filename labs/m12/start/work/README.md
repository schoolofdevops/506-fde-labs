# evals/

The cases and reports of the evaluation harness. Everything here is synthetic.

- `dev/v1/cases.jsonl` is the development set: the cases you tune against. One JSON line per case.
- `regression/v1/cases.jsonl` appears when you copy a failure into the regression set.
- A held-out `test/` set is kept apart. You do not look at it while you tune.

Do not edit a line of an older version in place once a report depends on it. A change to the labels is a new folder (`dev/v2`).
