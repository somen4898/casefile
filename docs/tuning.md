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
| 2 | single | 0/14 | 1/10 | Read the sides well, then listed both problem types nearly every time. The same answers score 10/14 and 0/10 if code compares the sides. |
| 2 | selfcheck, multi | not run | not run | Counts as a revision for both. |

**Revision 3, all versions, the last one.** Agents only read which side each paper points to, with a quote. Code compares the sides and names the problem. The reviewer and the self-check judge the reading, not the problems.

Decided before revision 3 was run: all versions use one revision, the one with the most agent-found claims right summed over the three versions, among those run on all three. This replaces "each version keeps its own best", which would have let the wording differ between versions.

| Revision | Version | Agent-found right | Clean wrongly queried | Notes |
|---|---|---|---|---|
| 3 | single | 11/14 | 0/10 | Misses are misread sides, mostly taking V2's side for V1's. |
| 3 | selfcheck | 12/14 | 0/10 | Fixed one misreading and accepted the rest. |
| 3 | multi | 10/14 | 1/10 | The reviewer accepted wrong readings, and twice sent back a right one until the limit because the papers disagreed. |

**Frozen: revision 3 for all versions** (33 of 42 summed over the versions, against 16 of 42 for revision 0). The "too easy" limit was not reached (11 of 14 is below 13), so the claims stay as built. The test claims are run once from here.
