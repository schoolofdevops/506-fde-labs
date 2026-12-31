# Adoption and outcome report

## Question
Is the draft assist being used on the cases where it could help, and is the work on those cases better? The report is for Anjali's steering group at Corvane. Every number is written with the count it was taken out of.

## Adoption
From `uv run python -m app.metrics funnel` on the recorded observation (three analysts, the same seven tickets each). An eligible case is a ticket where the assist offered a draft: 9 of 21 tickets opened were eligible. The assist was shown on 21 of 21 tickets, because the pilot was at the general stage when the observation ran, so exposure tells us nothing yet.

Of the 9 eligible cases, the draft was opened in 5 of 9. The application counts 3 of 9 as accepted, and of those 3, 1 of 3 was sent as it was and 2 of 3 were sent with edits. Kept, which leaves out a draft that was more than half rewritten, is 2 of 9. Rejected is 2 of 9. Every one of these denominators is under 10, so the funnel prints no percentage for them, and I do not either. If the same 3 accepted drafts were divided by every ticket opened they would read 3 of 21, which is a smaller number that answers a different question and is not the adoption rate.

Spend: the shown runs used the model units the funnel prints. A unit is a token as the model endpoint counted it, not money, and with 3 accepted drafts the cost per accepted draft is a rough size.

## Outcome
From `uv run python -m app.metrics compare` on the practice weeks. These are seeded practice data made for the lab, not Corvane's cases; the recorded observation has no reopens and no handling minutes, so this is the only place the lab can compare them.

In weeks 5 to 8, among eligible cases, 86 were shown the draft and 82 were not. Finished cases reopened 7 of 82 for the shown group and 9 of 80 for the others. The median minutes to finish were 18 and 19, so pooled the two groups look the same. Split by experience level the shown group is faster in both: new analysts 19 minutes against 23, experienced analysts 15 against 18. The groups are not alike: 48 of 86 shown cases were by new analysts against 13 of 82 not shown, and new analysts take longer on every case.

By case type, bug_report and login_access have under 10 cases in the shown group, so those rows carry counts only.

## What this does not show
It does not show that the draft made the difference. The people who were shown the draft are the opt-in group; they chose it, and they are mostly new analysts, so the groups differ in who they are as well as in what they were shown. A pooled number and the same number split by experience level can disagree, and the data alone does not say which to believe. The samples are small: the observation is three analysts, and most cells of the case type by level table hold under 10 cases. The reopen figures differ by a few cases and do not support a claim either way.

## Recommended staged comparison
Four weeks, two steps, the same case types in the same weeks. Weeks 1 and 2: Meera and Joel are shown the assist and Tomas is not. Weeks 3 and 4: Tomas is shown it as well, after we have read what his rewrites say the drafts are missing. Compare eligible cases only, by case type, and read new analysts and experienced analysts separately. Measures: opened the draft out of drafts shown, finished out of cases, reopened out of finished cases, and median minutes for any group with 10 or more finished cases. Print no percentage under 10 cases. Add two more analysts at week 3 if the cells are still too small.

## Owner
Dmitri, product manager at Quillstone, with Anjali for the customer side.

## Review date
2027-01-27. We will look at how many eligible cases each group has, and whether any case type by level cell has reached 10 cases.
