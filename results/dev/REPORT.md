# Results: dev claims

Three versions checked the same claims: `single` is one agent, `selfcheck` is one agent
that checks its own work, and `multi` is three agents with a review step.

## Main result

- Caught right: of claims with a planted problem that only an agent can find, how many
  were reported as exactly that problem and nothing else. Higher is better.
- Wrongly queried: of claims with nothing wrong, how many were flagged or gave up.
  Lower is better.

<!-- results -->
| Version | Caught right | Clean claims wrongly queried |
| --- | --- | --- |
| single | 6/14 (43%) | 0/10 (0%) |
| selfcheck | 10/14 (71%) | 0/10 (0%) |
| multi | 0/14 (0%) | 0/10 (0%) |
<!-- /results -->

## Is the difference real?

How many more planted problems `multi` caught right, in percentage points, on the same
claims. The 95% interval shows how much luck could move that number. If it includes zero,
this test cannot tell the two versions apart.

| Comparison | Difference | 95% interval |
| --- | --- | --- |
| multi - single | -43 | -71 to -14 |
| multi - selfcheck | -71 | -93 to -50 |

## Each problem type

Claims with this problem that were reported as exactly that problem.

| Problem | single | selfcheck | multi |
| --- | --- | --- | --- |
| expired_policy | 1/2 (50%) | 2/2 (100%) | 1/2 (50%) |
| over_limit | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) |
| duplicate_claim | 1/2 (50%) | 1/2 (50%) | 0/2 (0%) |
| damage_mismatch | 2/7 (29%) | 4/7 (57%) | 0/7 (0%) |
| story_mismatch | 4/7 (57%) | 6/7 (86%) | 0/7 (0%) |

## Before the review

How often the first answer of the investigating agent in `multi` was already exactly
right: 8/14 (57%) of the planted claims that only an agent can find.
Compare with `multi` in the main result to see what the review changed.

## Reading the papers

How often each detail was copied correctly from the papers. No answer counts as wrong.

| Detail | single | selfcheck | multi |
| --- | --- | --- | --- |
| policy_number | 30/30 (100%) | 30/30 (100%) | 30/30 (100%) |
| policy_start | 30/30 (100%) | 30/30 (100%) | 30/30 (100%) |
| policy_end | 30/30 (100%) | 30/30 (100%) | 30/30 (100%) |
| limit | 30/30 (100%) | 30/30 (100%) | 30/30 (100%) |
| crash_date | 30/30 (100%) | 30/30 (100%) | 30/30 (100%) |
| amount | 30/30 (100%) | 30/30 (100%) | 30/30 (100%) |
| parts | 18/30 (60%) | 18/30 (60%) | 3/30 (10%) |
| prior_claims | 29/30 (97%) | 29/30 (97%) | 28/30 (93%) |

## Giving up and sending back

Escalated: claims handed to a person unfinished. Send-backs: times the reviewer returned
the work, or `selfcheck` corrected its own answer, over all claims.

| Version | Escalated | Send-backs |
| --- | --- | --- |
| single | 0 | 0 |
| selfcheck | 0 | 40 |
| multi | 14 | 28 |

## Cost per claim

Averages. Calls are requests to the model, tokens are the pieces of text it read and
wrote, and seconds are the time taken.

| Version | Calls | Tokens | Seconds |
| --- | --- | --- | --- |
| single | 1.0 | 879 | 10.9 |
| selfcheck | 2.7 | 2053 | 18.2 |
| multi | 4.9 | 3509 | 28.3 |

```mermaid
xychart-beta
    title "Mean tokens per claim"
    x-axis [single, selfcheck, multi]
    y-axis "Tokens" 0 --> 3860
    bar [879, 2053, 3509]
```
