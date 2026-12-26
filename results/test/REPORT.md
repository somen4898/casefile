# Results: test claims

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
| single | 33/40 (82%) | 2/42 (5%) |
| selfcheck | 33/40 (82%) | 2/42 (5%) |
| multi | 27/40 (68%) | 7/42 (17%) |
<!-- /results -->

## Is the difference real?

How many more planted problems `multi` caught right, and how many more clean claims it
wrongly queried, in percentage points on the same claims. The 95% intervals show how much
luck could move those numbers. If one includes zero, this test cannot tell the two versions
apart on that number.

| Comparison | Caught right | 95% interval | Wrongly queried | 95% interval |
| --- | --- | --- | --- | --- |
| multi - single | -15 | -30 to +0 | +12 | +2 to +21 |
| multi - selfcheck | -15 | -30 to +0 | +12 | +2 to +21 |

## If the last answer had been kept

At the send-back limit `multi` hands the claim over unfinished, which counts as wrong.
At its own limit `selfcheck` keeps its last answer, which can still be right. This is what
`multi` would score under the rule `selfcheck` had. It was worked out after the test.

| Version | Caught right | Clean claims wrongly queried |
| --- | --- | --- |
| multi | 27/40 (68%) | 7/42 (17%) |
| multi, last answer kept | 34/40 (85%) | 7/42 (17%) |

## Each problem type

Claims with this problem that were reported as exactly that problem.

| Problem | single | selfcheck | multi |
| --- | --- | --- | --- |
| expired_policy | 6/6 (100%) | 6/6 (100%) | 5/6 (83%) |
| over_limit | 5/6 (83%) | 5/6 (83%) | 5/6 (83%) |
| duplicate_claim | 6/6 (100%) | 6/6 (100%) | 5/6 (83%) |
| damage_mismatch | 18/20 (90%) | 18/20 (90%) | 12/20 (60%) |
| story_mismatch | 15/20 (75%) | 15/20 (75%) | 15/20 (75%) |

## What the review changed

The first answer of the investigating agent in `multi`, against the end of the run.
Planted means claims with a problem that only an agent can find.

| Claims | Stayed right | Right, then lost | Fixed | Stayed wrong |
| --- | --- | --- | --- | --- |
| planted | 25 | 7 | 2 | 6 |
| clean | 35 | 0 | 0 | 7 |

## Reading the papers

How often each detail was copied correctly from the papers. No answer counts as wrong.

| Detail | single | selfcheck | multi |
| --- | --- | --- | --- |
| policy_number | 100/100 (100%) | 100/100 (100%) | 99/100 (99%) |
| policy_start | 100/100 (100%) | 100/100 (100%) | 100/100 (100%) |
| policy_end | 100/100 (100%) | 100/100 (100%) | 100/100 (100%) |
| limit | 100/100 (100%) | 100/100 (100%) | 100/100 (100%) |
| crash_date | 100/100 (100%) | 100/100 (100%) | 100/100 (100%) |
| amount | 100/100 (100%) | 100/100 (100%) | 100/100 (100%) |
| parts | 100/100 (100%) | 100/100 (100%) | 100/100 (100%) |
| prior_claims | 100/100 (100%) | 100/100 (100%) | 99/100 (99%) |

## Giving up and sending back

Escalated: claims handed to a person unfinished. Send-backs: times the reviewer returned
the work, or `selfcheck` corrected its own answer, over all claims.

| Version | Escalated | Send-backs |
| --- | --- | --- |
| single | 0 | 0 |
| selfcheck | 0 | 4 |
| multi | 7 | 19 |

## Cost per claim

Averages. Calls are requests to the model, tokens are the pieces of text it read and
wrote, and seconds are the time taken. The runs were local and free: the last column
estimates the same tokens at [DeepInfra's price](https://deepinfra.com/Qwen/Qwen3.5-9B) on 2026-12-26,
$0.10 per million tokens read and $0.15 per million written.

| Version | Calls | Tokens | Seconds | Hosted, per 1,000 claims |
| --- | --- | --- | --- | --- |
| single | 1.0 | 951 | 11.5 | $0.11 |
| selfcheck | 2.0 | 1819 | 16.3 | $0.21 |
| multi | 3.4 | 2551 | 19.0 | $0.28 |

```mermaid
xychart-beta
    title "Mean tokens per claim"
    x-axis [single, selfcheck, multi]
    y-axis "Tokens" 0 --> 2807
    bar [951, 1819, 2551]
```
