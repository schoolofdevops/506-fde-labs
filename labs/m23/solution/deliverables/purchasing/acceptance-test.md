# Acceptance test

## Decision to improve
The weekly reorder: which parts to order, how many, and whether to pay to rush one.

## Measure
Stockout item-days: a part with a warehouse count of zero on a day, counted from the ERP's daily warehouse counts for the last 28 days.

## Pass condition
On the same 28 days replayed through the new reorder rule, stockout item-days fall from 17 to at most 8, and expedited purchase orders do not rise above today's count.

## Unit of measure
Every quantity is counted in pieces (each), the way the warehouse counts. A case on the supplier sheet is converted with the pack size on that sheet, for example 1 case of seals = 12 pieces, 1 case of bearings = 20 pieces.

## Budget limit
400,000 rupees a week. Above it the director signs; the agent only prepares a recommendation and the buyer presses the button.
