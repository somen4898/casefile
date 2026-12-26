# Casefile

**Do three AI agents with a review step check car insurance claims better than one agent? Here, no: they caught about as many problems at best, and cost 2.7 times the tokens.**

Casefile reads the papers of a claim, looks for problems, recommends *pay* or *query*, and then waits for a person. I built it three ways and ran each version once on the same 100 claims, which are based on real US crashes. I planted a known problem in 58 of them and left 42 clean. Everything runs on a laptop with a local model and costs nothing.

## Result

<!-- results -->
| Version | Caught right | Clean claims wrongly queried |
| --- | --- | --- |
| single | 33/40 (82%) | 2/42 (5%) |
| selfcheck | 33/40 (82%) | 2/42 (5%) |
| multi | 27/40 (68%) | 7/42 (17%) |
<!-- /results -->

- **Caught right:** the version reported exactly the planted problem and nothing else. Only the 40 claims whose problem needs an agent to find it count here.
- **Clean claims wrongly queried:** nothing was wrong with the claim, but it was flagged or not finished.

Three agents used 2.7 times the tokens and queried more clean claims. How they did at catching problems depends on one rule. When the reviewer keeps refusing, the claim goes to a person unfinished, and I had decided before the test that this counts as not caught. When the self-checking agent keeps correcting itself, its last answer is kept. Under that same rule, which I worked out after the test, the three agents score about the same as one:

| Version | Caught right | Clean claims wrongly queried |
| --- | --- | --- |
| multi, last answer kept | 34/40 (85%) | 7/42 (17%) |

So the fair reading is: **three agents were no better at catching problems, and probably worse at leaving clean claims alone.** These are the differences in percentage points under the rule set before the test:

| Comparison | Caught right | 95% interval | Wrongly queried | 95% interval |
| --- | --- | --- | --- | --- |
| multi - single | -15 | -30 to +0 | +12 | +2 to +21 |
| multi - selfcheck | -15 | -30 to +0 | +12 | +2 to +21 |

An interval that reaches zero means the gap could be luck. The one for clean claims just misses zero, but it rests on only five claims.

### Why three agents didn't pay off

This compares the investigating agent's first answer with the end of the run:

| Claims | Stayed right | Right, then lost | Fixed | Stayed wrong |
| --- | --- | --- | --- | --- |
| planted | 25 | 7 | 2 | 6 |
| clean | 35 | 0 | 0 | 7 |

- **Splitting the work didn't help.** Before any review, the investigator was right on 32 of the 40 planted claims, against 33 for the single agent. On clean claims it was right on 35 of 42, against 40.
- **The reviewer missed most real mistakes.** It accepted 13 wrong answers, including all 7 on clean claims, and got 2 fixed.
- **It refused 7 right answers until the limit.** The answers never became wrong, but the claims went to a person unfinished.
- **It decided before it thought.** The reviewer's answer format asks for the verdict first and the reasons second. In most of those 7 claims it answered "reject" and then argued for accepting. One ends: *"Conclusion: The reading is accurate based on the text provided. I should accept it."* The verdict was already written by then, which is probably why the reasons could not change it. That is a flaw in my design as well as the model, and the self-checking agent did not share it, because it gives its verdict last. Asking the reviewer for its reasons first is the next thing I would test.

The larger gain came from changing the task, not from adding agents. At first the agents had to name the problem. Now they only read which side of the car each paper points to, and code compares the sides. Together with clearer wording, that took the single agent from 6 to 11 right out of 14 development claims, and the three agents from 0 to 10 ([tuning log](docs/tuning.md)).

### Cost

| Version | Calls | Tokens | Seconds | Hosted, per 1,000 claims |
| --- | --- | --- | --- | --- |
| single | 1.0 | 951 | 11.5 | $0.11 |
| selfcheck | 2.0 | 1819 | 16.3 | $0.21 |
| multi | 3.4 | 2551 | 19.0 | $0.28 |

These are averages per claim on an M3 Pro with 18 GB. The runs were free. The last column estimates the same tokens at [DeepInfra's price](https://deepinfra.com/Qwen/Qwen3.5-9B) on 2026-12-26. The [full report](results/test/REPORT.md) has the token chart, each problem type and how well the papers were copied.

## What the agents look for

One claim, shortened. The driver and the crash report disagree, so it should be queried:

> **Driver's statement:** The other vehicle then struck the front of my car. The damage was to the front of my car.
>
> **Crash report (the insured car is V1):** Vehicle 1 moved into lane three where the front of Vehicle 2 struck the back of Vehicle 1.

| Problem | What is wrong | Found by |
| --- | --- | --- |
| `damage_mismatch` | the repair estimate is for the wrong side of the car | agent reads, code compares |
| `story_mismatch` | the driver names the wrong side of the car | agent reads, code compares |
| `expired_policy` | the policy ended before the crash | code, from the fields the agent copied |
| `over_limit` | the amount is above the policy limit | code, from the fields the agent copied |
| `duplicate_claim` | the same crash was already claimed | code, from the fields the agent copied |

## What is real and what is simulated

- **Real:** the crashes. The accounts, vehicles and damaged sides come from NHTSA's 2022 Crash Investigation Sampling System.
- **Simulated:** the policy, claim form, prior claims, repair estimate and all prices are made by code. The driver's statement is written by `gemma3:12b`. The planted problems are mine too. No real claim or customer is involved.

## How a claim runs

```mermaid
flowchart LR
    P[Papers] --> E[Extractor<br/>copies the fields]
    E --> C[Code checks<br/>dates, limit, duplicates]
    C --> I[Investigator<br/>reads the sides]
    I --> R[Reviewer]
    R -- sent back, at most twice --> I
    R -- accepted --> D[Code recommends<br/>pay or query]
    D --> W[Waits for a person]
    E -. any limit reached .-> X[Handed over unfinished]
    I -. any limit reached .-> X
    R -. any limit reached .-> X
    X --> W
```

| Version | How it works |
| --- | --- |
| `single` | one agent does all the reading in one call |
| `selfcheck` | the same agent, then checks its own answer up to twice |
| `multi` | the three agents above |

`selfcheck` is there so that a win for `multi` could not simply mean "it was checked twice".

**Kept under control**

- **Bounded:** at most 12 model calls, 2 send-backs and 2,000 tokens per answer. No new call starts after 30,000 tokens.
- **Checked:** each side comes with a quote. If the quote is not in the papers, the agent gets one more try and then the claim goes to a person.
- **Never pays:** there is no payout action. Every path, including a failed one, ends by waiting for a person to approve or reject.
- **Can be resumed and replayed:** each step is saved with LangGraph's SQLite checkpointer. A stopped run continues where it was, and a finished one can be run again from a saved step ([example](results/replay.txt)).

## Limits of this test

- **It is small.** With 40 planted claims, luck alone can move the scores by several points.
- **The task is narrow.** It mostly measures whether an agent reads the right side of the right car. It says little about harder claims work.
- **The versions differ in more than the number of agents.** Two differences are described above. What happens at the limit counts against the three agents, and when the verdict is given may do so too.
- **One small model.** A stronger reviewer, or one that gives its reasons first, could change the result.
- **The planted problems are plain.** Real fraud is subtler than parts from the opposite side of a car.
- **No person has checked the claims.** Claude read the 30 development claims while building this. The 100 test claims were only checked by code, and a few statements may name both sides of the car. An independent AI review found two crash reports (test-005 and test-046) that can fairly be read either way. Every version was marked wrong on both.
- **Tuning was limited.** There were three rounds, on the development claims only, with the same wording for every version. Two of them ran only on the single agent, so its mistakes shaped the wording most. The test claims were run once, after the prompts were frozen.

## Run it

You need [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com).

```console
$ uv sync
$ uv run pytest -q                     # no model needed
$ ollama pull qwen3.5:9b
$ mv results/dev results/dev-original  # finished claims are skipped, so set mine aside
$ for v in single selfcheck multi; do uv run casefile run --version $v --split dev; done
$ uv run casefile report --split dev   # writes results/dev/REPORT.md
$ uv run casefile replay multi-dev-001
$ uv run casefile approve multi-dev-001   # or reject
```

The three runs took about 25 minutes on my laptop. Approve, reject and replay need a run made on your own machine, because the saved steps are not in the repo.

The claims are in `claims/`. To build them again, run `ollama pull gemma3:12b`, `uv run casefile fetch` and `uv run casefile build`. The download is checked against a fixed checksum.

The [design](docs/superpowers/specs/2026-12-26-casefile-design.md) lists every choice and the rules that were set before the test.

## Credit

Crash data: National Highway Traffic Safety Administration, Crash Investigation Sampling System, [2022 files](https://static.nhtsa.gov/nhtsa/downloads/CISS/2022/CISS_2022_CSV_files.zip). NHTSA has no part in this project.
