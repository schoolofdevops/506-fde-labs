# Rollout plan

## Diagnosis
Analysts bypass the assist for two different reasons, and the data tells them apart. Of the 9 sessions where the page offered a draft, 4 were poor placement (the draft was never opened: it was never in view, or it came into view after the analyst had started typing), 3 were low trust (the draft was opened and then discarded or rewritten past half) and 2 were used. The page puts the assist below the note box, which is the box analysts type in, so the placement sessions are what the page layout predicts.

## Evidence
From `uv run python -m app.adoption report`: 4 of 9 sessions with a draft were placement, 3 of 9 were low trust and 2 of 9 were used. In all 3 low trust sessions an evidence link was followed before the draft was opened. The application's own counts say 3 of 9 drafts were accepted, used as is or with edits, and that count includes a draft that was rewritten by three quarters. From `uv run python -m app.adoption replay`: as recorded, the assist was in view before the first keystroke in 5 of 9 sessions.

## Change tested
One setting, `ASSIST_PLACEMENT=before_note`, which puts the assist above the note box. It was tested by replaying the 9 recorded sessions with the blocks of the page in the new order, and the live page was restarted with the setting to confirm the new order.

## Result
With the assist above the note box it would be in view before the first keystroke in 9 of 9 sessions instead of 5 of 9. All 4 of 4 placement sessions gain it. The 3 of 3 low trust sessions already had it in view, so this change does not help them: they need a different answer, which starts with reading what was rewritten.

## Narrower scope
From now on the assist is shown to meera and joel only, through the opt-in group, with the assist above the note box. tomas keeps the evidence panel for now, and we review with him the drafts he rewrote and discarded, because they are the clearest description of what the drafts are missing. Nobody else is added until the review date.

## What we are not claiming
A replay of recorded sessions shows where the assist would be. It does not show that analysts would open it, trust it or send it. Three analysts are a small look that finds problems, not a rate for the whole team. A week of the narrower rollout, with the opened and accepted counts compared against the same week before, would show it.

## Owner
Dmitri, product manager at Quillstone, with Anjali for the customer side.

## Review date
2027-01-12. We will look at how many drafts the opt-in group opens, and at what tomas's rewrites say the drafts are missing.
