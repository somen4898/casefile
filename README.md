# Casefile

**Do three AI agents check car insurance claims better than one? In this test, no.**

[![ci](https://github.com/somen4898/casefile/actions/workflows/ci.yml/badge.svg)](https://github.com/somen4898/casefile/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.12%2B-blue)
![license](https://img.shields.io/badge/license-Apache--2.0-green)

[Overview](#overview) · [Results](#results) · [What it looks for](#what-it-looks-for) · [How it works](#how-it-works) · [Limits of the test](#limits-of-the-test) · [Run it](#run-it)

## Overview

Teams of AI agents are popular, but they cost more to run than a single agent. I wanted to measure whether the extra agents are worth it.

Casefile reads the papers of a car insurance claim, looks for problems and recommends *pay* or *query*. A person always makes the final decision. I built it three ways and gave each one the same 100 claims.

```mermaid
flowchart TB
    A[Real US crash records] --> B[<b>100 simulated claims</b><br/>58 with a problem<br/>42 clean]
    B --> C[<b>single</b><br/>one agent]
    B --> D[<b>selfcheck</b><br/>one agent that checks itself]
    B --> E[<b>multi</b><br/>three agents and a review]
    C --> F[Compare with the known answers]
    D --> F
    E --> F
```

`selfcheck` is the control. Without it, a win for `multi` could just mean that checking twice helps.

Everything runs on a laptop with a free local model (`qwen3.5:9b`).

## Results

<!-- results -->
| Version | Caught right | Clean claims wrongly queried |
| --- | --- | --- |
| single | 33/40 (82%) | 2/42 (5%) |
| selfcheck | 33/40 (82%) | 2/42 (5%) |
| multi | 27/40 (68%) | 7/42 (17%) |
<!-- /results -->

- **Caught right:** it reported exactly the planted problem and nothing else. This counts the 40 claims whose problem only an agent can find. Higher is better.
- **Clean claims wrongly queried:** nothing was wrong, but the claim was flagged or not finished. Lower is better.

**Three agents were no better at catching problems, and probably worse at leaving clean claims alone. They also used 2.7 times the tokens.**

### Why 27 is not the whole story

When the reviewer keeps refusing an answer, `multi` hands the claim to a person unfinished. I decided before the test that this counts as not caught. `selfcheck` has a softer rule: it keeps its last answer. After the test I also scored `multi` under that rule, and it did about as well as one agent:

| Version | Caught right | Clean claims wrongly queried |
| --- | --- | --- |
| multi, last answer kept | 34/40 (85%) | 7/42 (17%) |

### Could it be luck?

Differences in percentage points, under the rule set before the test:

| Comparison | Caught right | 95% interval | Wrongly queried | 95% interval |
| --- | --- | --- | --- | --- |
| multi - single | -15 | -30 to +0 | +12 | +2 to +21 |
| multi - selfcheck | -15 | -30 to +0 | +12 | +2 to +21 |

If an interval reaches zero, the gap could be luck. The one for clean claims just misses zero, but it rests on only five claims.

### Why three agents didn't help

This compares the investigator's first answer with the end of the run:

| Claims | Stayed right | Right, then lost | Fixed | Stayed wrong |
| --- | --- | --- | --- | --- |
| planted | 25 | 7 | 2 | 6 |
| clean | 35 | 0 | 0 | 7 |

1. **Splitting the work didn't help.** Before any review, the investigator had 32 of the 40 planted claims right. The single agent had 33.
2. **The reviewer missed most mistakes.** It accepted 13 wrong answers and got 2 fixed.
3. **It refused 7 right answers** until the run hit its limit. In most of them it answered "reject" and then argued for accepting. One ends: *"The reading is accurate based on the text provided. I should accept it."*

The third point is partly my design. The reviewer has to give its verdict before its reasons, so the reasons probably came too late to change it. `selfcheck` gives its verdict last. Asking the reviewer for its reasons first is the next thing I would test.

**What did help was a simpler task.** At first the agents had to name the problem. Now they only say which side of the car each paper points to, and code compares the sides. With clearer wording as well, the single agent went from 6 to 11 right out of 14 practice claims, and the three agents from 0 to 10 ([tuning log](docs/tuning.md)).

### Cost per claim

| Version | Calls | Tokens | Seconds | Hosted, per 1,000 claims |
| --- | --- | --- | --- | --- |
| single | 1.0 | 951 | 11.5 | $0.11 |
| selfcheck | 2.0 | 1819 | 16.3 | $0.21 |
| multi | 3.4 | 2551 | 19.0 | $0.28 |

Measured on an M3 Pro with 18 GB. My runs were free. The last column estimates the same tokens at [DeepInfra's price](https://deepinfra.com/Qwen/Qwen3.5-9B) on 2026-12-26.

More tables are in the [full report](results/test/REPORT.md).

## What it looks for

Here is one claim, shortened. The two papers disagree, so it should be queried:

> **Driver:** The damage was to the **front** of my car.
>
> **Crash report:** the front of Vehicle 2 struck the **back** of Vehicle 1 *(the driver's car)*.

| Problem | What is wrong | How it is found |
| --- | --- | --- |
| `story_mismatch` | the driver names the wrong side of the car | an agent reads the sides, code compares them |
| `damage_mismatch` | the repair estimate is for the wrong side | an agent reads the sides, code compares them |
| `expired_policy` | the policy ended before the crash | an agent copies the dates, code checks them |
| `over_limit` | the amount is above the policy limit | an agent copies the amounts, code checks them |
| `duplicate_claim` | the same crash was already claimed | an agent copies the past claims, code checks them |

| Real | Simulated |
| --- | --- |
| The crash reports, cars and damaged sides, from the US road safety agency (NHTSA) | The policy, claim form, repair estimate, past claims and all prices, made by code |
| | The driver's statement, written by another local model (`gemma3:12b`) |
| | The planted problems |

No real claim or customer is involved.

## How it works

This is the three-agent version. Blue boxes are AI agents and grey boxes are plain code.

```mermaid
flowchart TB
    P[/Claim papers/] --> E[<b>Extractor</b><br/>copies dates, amounts and parts]
    E --> C[<b>Code checks</b><br/>expired, over limit, duplicate]
    C --> I[<b>Investigator</b><br/>reads which side each paper points to]
    I --> R[<b>Reviewer</b><br/>accepts or sends back]
    R -- "sent back, at most twice" --> I
    R -- accepted --> D[<b>Code compares the sides</b><br/>and recommends pay or query]
    D --> W([A person approves or rejects])
    R -. "a limit is reached" .-> X[Handed over unfinished]
    X --> W

    classDef agent fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef code fill:#f1f5f9,stroke:#64748b,color:#0f172a
    classDef person fill:#dcfce7,stroke:#16a34a,color:#14532d
    class E,I,R agent
    class C,D,X code
    class W person
```

The other two versions use the same model, papers, rules and code checks. `single` does all the reading in one call. `selfcheck` does the same, then checks its own answer up to twice.

### Safety rules

- **It never pays.** There is no payout action. Every run ends by waiting for a person.
- **It always stops.** At most 12 model calls, 2 send-backs and 2,000 tokens per answer, and no new call after 30,000 tokens. Any agent that hits a limit hands the claim to a person.
- **It has to quote.** Each side comes with a quote from the papers. An invented quote gets one retry, then the claim goes to a person.
- **It can continue and replay.** Every step is saved, so a stopped run picks up where it was and a finished one can be run again from a saved step ([example](results/replay.txt)).

### Where things are

| Path | What it holds |
| --- | --- |
| `src/casefile/graph.py` | the three versions, their prompts and limits (LangGraph) |
| `src/casefile/claims.py`, `ciss.py` | building claims from the crash data |
| `src/casefile/checks.py` | the rules that plain code checks |
| `src/casefile/run.py`, `report.py` | running, resuming, replaying and scoring |
| `claims/` | 30 practice claims and 100 test claims |
| `results/` | every answer from every run, and the reports |
| [`docs/`](docs/superpowers/specs/2026-12-26-casefile-design.md) | the design, with the rules set before the test, and the tuning log |

## Limits of the test

- **It is small.** With 40 planted claims, luck alone can move a score by several points.
- **It is narrow.** It mostly measures whether an agent reads the right side of the right car. Real fraud is subtler.
- **It uses one small model.** A stronger reviewer could change the result.
- **The versions differ in more than the number of agents.** The rule at the limit counts against `multi`, and giving the verdict first may do so too.
- **No person has checked the claims.** Claude read the 30 practice claims while building this. The test claims were checked by code. An independent AI review found two crash reports (test-005 and test-046) that can be read either way, and every version was marked wrong on both. A few driver statements may name both sides of the car.
- **Tuning was limited.** There were three rounds, on the practice claims only, with the same wording for every version. Two rounds ran only on the single agent, so its mistakes shaped the wording most. The test claims were run once, after the prompts were frozen.

## Run it

You need [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com).

**Check the code** (no model needed):

```console
$ uv sync
$ uv run pytest -q
```

**Run the 30 practice claims** (about 25 minutes on my laptop):

```console
$ ollama pull qwen3.5:9b
$ mv results/dev results/dev-original   # finished claims are skipped, so set mine aside
$ for v in single selfcheck multi; do uv run casefile run --version $v --split dev; done
$ uv run casefile report --split dev    # writes results/dev/REPORT.md
```

**Replay a claim, then make the decision** (after your own run, because saved steps are not in the repo):

```console
$ uv run casefile replay multi-dev-001
$ uv run casefile approve multi-dev-001   # or reject
```

**Build the claims again** (optional):

```console
$ ollama pull gemma3:12b
$ uv run casefile fetch
$ uv run casefile build
```

## Licence and credit

The code is under the [Apache License 2.0](LICENSE).

Crash data: National Highway Traffic Safety Administration, Crash Investigation Sampling System, [2022 files](https://static.nhtsa.gov/nhtsa/downloads/CISS/2022/CISS_2022_CSV_files.zip). NHTSA has no part in this project.
