# Reverse demo plan

## Who runs it

Kenji runs every step, from the runbook only. Anjali, Tomas and Farah watch, and the vendor engineer watches too. The watchers say nothing while a step runs; they write down each place where Kenji had to guess.

## What is staged

Before the step that inspects errors, the vendor makes every list read answer 429 and sets the saved copies back three hours. The drill recovers it through the runbook's own recover step. If the runbook fails to recover it, the drill puts it right afterwards and says so.

## Pass conditions

Every step passes as written, with Kenji's own permissions. The failure is recovered by the runbook's steps. Nothing was fixed by hand. The runbook's owner and every owner in the ownership table are Corvane people.

## If a step fails

The watcher writes the gap down in one sentence. The runbook is changed and the drill is run again from the start. If the gap is a permission, Anjali and Farah decide between changing the step and a narrow grant for one exact command.

## Owner

anjali

## Review date

2027-01-29
