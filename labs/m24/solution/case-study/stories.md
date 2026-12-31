# Three stories

## Customer-facing
The buyer wanted fewer missed parts, and I told him what I could show and what I could not. I showed the count of days a part was missing and a simulated figure beside it. I said plainly that nobody had measured the simulated one, and he asked for the assumption in writing. That is decision D1 and D3 in the log.

## Debugging
My check passed, then a fresh copy of the repository failed because the data folder was missing. Git had been told to ignore it by a line in the ignore file I had started from. I found the rule with one command, removed the line and cloned again. It belongs next to decision D3: reuse only counts if a stranger can run it.

## Changing direction
I first wrote that stockouts fell by half. Reading it back, I could not show where the number came from, so I replaced it with a counted figure and a simulated one, each labelled. I changed direction because a reader needed to trust the number. See decision D4.
