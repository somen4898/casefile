# Casefile: design

Status: the owner chose the project and approach A, and told Claude to make the remaining choices (2026-12-26). Everything marked **call** is Claude's choice, not the owner's.

## Intent

A portfolio project that shows a multi-agent system kept under control, and measures whether several agents were worth it.

**The question:** on car insurance claims, do three agents with a review step catch more problems than one agent, and what do the extra calls cost?

## Goals

1. Process a claim from papers to a recommendation, then wait for a person.
2. Never pay: the system has no payout action. Approval only records a person's answer.
3. Stop every run: step, retry and token limits enforced in code.
4. Resume or replay a run from a saved point.
5. Compare three agents with one agent on the same claims.

**Not goals:** web interface, server, real claims handling, price checking, photos, fine-tuning, support for several model providers.

**Failure even if it works:** hiding that the paperwork is simulated; claiming the multi-agent version won when the interval includes zero; tuning on the test claims.

## Constraints

- Free. All model calls go to local Ollama. No paid API, and code never calls Claude.
- YAGNI, KISS, Ponytail (full). Test-first.
- Python 3.12+, uv, pytest, ruff. Same layout as `dryrun-v2`.
- Runs on an M3 Pro with 18 GB, so one model is loaded at a time.
- Nothing goes on GitHub without the owner's yes. NHTSA's reuse terms are not confirmed, so downloaded data, generated claims and raw runs stay out of git.

## Approaches

| | Trade-off |
|---|---|
| **A. Code routes, three agents judge (chosen)** | Predictable and testable. Looks less autonomous. |
| B. An AI supervisor routes | Flexible, but claims follow the same steps, so it adds cost and loops for little. |
| C. No framework | Fewer dependencies, but rebuilds saving, resuming and pausing. |

## Data

**Real:** NHTSA Crash Investigation Sampling System (CISS), 2022 CSV files: `https://static.nhtsa.gov/nhtsa/downloads/CISS/2022/CISS_2022_CSV_files.zip`. The download is checked against a sha256 stored in the code. Used: `CRASH.SUMMARY` (written account), `CRASHYEAR`, `CRASHMONTH`, `GV.DAMPLANE` (side with the main damage), `GV.MODELYR`, and `Make` and `Model` from `VPICDECODE`. Read as latin-1.

**Which crashes (call):** two vehicles and one impact (`CRASH.EVENTS` is 1); the insured vehicle is V1; its `DAMPLANE` is F, B, L or R and no `CDC` row for it names another side, so damage on the opposite side cannot be genuine; the summary contains a word for that side; make and model are present.

**Simulated, built from each crash:**

| Paper | Made by |
|---|---|
| Policy: number, start and end dates, limit | code |
| Claim form: claim number, policy number, crash date, amount claimed | code |
| Repair estimate: parts with prices, adding up to the amount claimed | code, from a parts list per side |
| Claimant statement: what happened, in the first person | `gemma3:12b`, from the crash account |
| Prior claims list | code |

The crash account itself is given to the agents as the "crash report". `DAMPLANE` is never shown to them: it is only used to build claims and answers. CISS gives a month, not a day, so the day is simulated. All prices are invented and the README says so.

**Planted problems, at most one per claim:**

| Problem | How it is planted | Found by |
|---|---|---|
| `expired_policy` | policy ends before the crash date | code |
| `over_limit` | amount claimed is above the limit | code |
| `duplicate_claim` | a prior claim has the same policy, crash date and amount | code |
| `damage_mismatch` | the estimate lists parts from the opposite side of the car | agent |
| `story_mismatch` | the statement says the opposite side was hit; the estimate stays correct | agent |

**Checks on the generated statement:** code requires it to name the intended side and not the opposite one, with three attempts before that crash is skipped. All development claims are read by Claude, and the README says so. They are never described as human-reviewed.

**Sizes (call):** 20 development claims (10 clean, 2 per problem) and 100 test claims (50 clean, 10 per problem), from different crashes, with a fixed seed. Prompts and limits are settled on the development claims and committed before the test claims are run once.

## How a claim runs

```
papers -> extract -> code checks -> investigate -> review -> wait for a person -> end
                                        ^             |
                                        +--sent back--+   at most 2 times
any limit reached -> escalated, waits for a person
```

- **Extractor** (model): reads the papers as text and fills typed fields: dates, amounts, limit, policy number, parts, prior claims.
- **Code checks:** the three rules above, run on the extracted fields. No model.
- **Investigator** (model): compares the crash report with the statement and the estimate. Returns findings, each with a problem type and an exact quote from the papers.
- **Reviewer** (model): accepts the investigator's findings or sends them back with typed reasons. Code first rejects any quote that is not in the papers.
- **Recommendation** (code): any finding means `query`, none means `pay`. A run that hits a limit is `escalated`.
- **Person:** the graph pauses with LangGraph `interrupt()`. `casefile approve` or `casefile reject` records the answer. Evaluation stops at the pause and never invents an approval.

Agents pass typed Pydantic objects, never free text on its own. Ollama is given the JSON schema. An invalid answer gets one retry, which counts towards the limits, and then the run is escalated.

**Limits (call, adjustable only on development claims):** 12 model calls, 2 send-backs, 30,000 tokens per claim. They are checked before each model call, so a run can pass the token limit by at most one call.

**State:** LangGraph's SQLite checkpointer, one file, one thread per claim and run.

**Trace:** one JSON line per step in `runs/<run>/trace.jsonl`: claim, step, tokens in and out, seconds, outcome.

## The single agent

One model call reads the same papers and returns the extracted fields and the findings together. The same code checks, quote check, JSON retry and recommendation rule apply. Same model, temperature 0, same seed. The only difference is splitting the work and reviewing it. It is built first, as the score to beat.

## Models (call)

`qwen3.5:9b` for every agent, with thinking off. `gemma3:12b` only writes statements, so the model being tested did not write its own test.

## Measuring

- **Main number:** share of the 20 test claims with an agent-found problem that were caught with the right type.
- **Also:** the same for each problem type; share of clean claims wrongly queried; extraction accuracy per field; escalations; send-backs; calls, tokens and seconds per claim.
- **Comparison:** the paired difference between the two versions with a 95% bootstrap interval over claims. With only 20 such claims the interval will be wide, and the README says so.
- **Cost:** tokens per claim are measured and charted. A money figure is an estimate from one published hosted price, cited with its date.

## Commands

`casefile fetch`, `casefile build`, `casefile run --agent single|multi --split dev|test`, `casefile approve|reject <thread>`, `casefile replay <thread>`, `casefile report`.

## Done means

- 100 test claims run through both versions, each with its traced path.
- One run replayed from a mid-run checkpoint reaches the same recommendation and problem types.
- A test with a scripted model shows a send-back that still finishes, and one that loops until the limit stops it. The real number of send-backs is reported, even if it is zero.
- Tests show that no path reaches the end without a person's answer.
- `casefile report` writes the results table and cost chart, and every README number comes from it.
- CI runs lint and all tests that need no model.

## Left to the builder

Module layout, prompt wording, parts lists and price ranges, chart style. Prefer few files.
