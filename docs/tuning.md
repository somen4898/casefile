# Tuning log

Development claims only: 14 with an agent-found problem, 10 clean, 6 with a code-found problem.
Each version gets at most three prompt revisions. A change to shared wording counts as one for every version.
The version kept is the one with the most agent-found claims right, then the fewest clean claims wrongly queried.

Decided before revision 1 was written: the "too easy" rule in the design (13 of 14 right and at most 1 clean claim wrongly queried) applies to the single agent's score after any revision, not only the first run. The claims can be rebuilt in the harder form once.

| Revision | Version | Agent-found right | Clean wrongly queried | Notes |
|---|---|---|---|---|
| 0 | single | 6/14 | 0/10 | Finds the planted problem but often reports the other type too. In 12 of 30 claims it misread a field, nearly always by copying prices into the part names. |
| 0 | selfcheck | 10/14 | 0/10 | Removes some of the extra findings. Rarely says "accept", even when it changes nothing. |
| 0 | multi | 0/14 | 0/10 | The investigator's first answer was right on 8/14. The reviewer then sent back correct findings until the limit: 13 claims hit it and 1 gave two invalid answers. |

**Revision 1, all versions.** Shared wording: each problem is its own comparison with the crash report, and the estimate and statement disagreeing with each other is not a problem of its own; part names go without prices; every prior claim is listed. `selfcheck` and `multi` also get one shared explanation of what "accept" means.

| Revision | Version | Agent-found right | Clean wrongly queried | Notes |
|---|---|---|---|---|
| 1 | single | 8/11, stopped | 3/10 | Stopped at claim 27 of 30. The model argued with itself in the free-text reasoning, flagged clean claims, and on dev-027 wrote over 10,000 tokens until the 5-minute timeout. |
| 1 | selfcheck, multi | not run | not run | Dropped with the single agent's round. It still counts as a revision for both. |

After revision 1, every model answer is capped at 2,000 tokens. A cut answer is invalid and gets the normal single retry.

**Revision 2, all versions.** The free-text reasoning is replaced by three typed facts in every judging step: the side the crash report gives, the side the driver gives, and the sides the estimate covers.

| Revision | Version | Agent-found right | Clean wrongly queried | Notes |
|---|---|---|---|---|
