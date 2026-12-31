# Marlow Pumps: a purchasing agent that prevents stockouts (synthetic)

## Customer
Marlow Pumps, a pump manufacturer. A made-up company: every name, part and figure in this repository is synthetic.

## Problem
The weekly reorder: which parts to order, how many, and whether to pay to rush one. The acceptance test in evidence/acceptance-test.md says how it is measured: a measure the data can show today, today's figure and how far it must fall.

## Background
I reused the reader and the profile file of the Corvane connector, and the same interview habits as in the earlier engagement.

## What I built
- `data/`: the 28 days of warehouse counts and the purchase orders of the practice ERP, as seeded files.
- `outcomes.csv`: two counted figures, each with a simulated figure beside it and the assumption it rests on (`assumptions.json`).
- `evidence/`: the acceptance test, the plan, the profile of the third source and the fields that do not reach the canonical record.
- `decisions.md`: why each choice was made, with the file that shows it.
- `reproduce.py`: recounts everything from `data/` and checks `outcomes.csv`.
- Reused from the earlier engagement: The reader and the profile file of the Corvane connector, with the contract tests run for the new source.

## Outcomes
Counted from the seeded data: 17 stockout item-days and 4 expedited purchase orders in 28 days. Simulated: if an agent had flagged 60 percent of the reorders one cycle earlier, stockout item-days would fall from 17 to 7 and expedited purchase orders from 4 to 2. The acceptance test asks for at most 8, so the simulation meets it. These figures are simulated from seeded data: no agent ran at a customer, and the 60 percent is an assumption, not a measurement.

## How to reproduce
Needs only `git` and `python3`: no install, no network, no account.

    git clone <the address of this repository> case-study
    cd case-study
    python3 reproduce.py

It recounts both measures from `data/`, applies the assumption in `assumptions.json` and compares the figures with `outcomes.csv`. The last line says PASS or FAIL.

## Limits
Everything here replays made-up data. No agent ran and no purchase was made. The 60 percent is an assumption, and the conversion from cases to pieces is a decision in this log, not something the connector carries.
