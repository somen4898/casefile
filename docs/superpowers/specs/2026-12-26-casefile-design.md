# Casefile: design

Status: the owner chose the project and approach A, and told Claude to make the remaining choices (2026-12-26). Everything marked **call** is Claude's choice, not the owner's.

## Intent

A portfolio project that shows a multi-agent system kept under control, and measures whether several agents were worth it.

**The question:** on car insurance claims, do three agents with a review step catch more problems than one agent, and is that because the work is split up or only because it gets checked twice? What do the extra calls cost?

## Goals

1. Process a claim from papers to a recommendation, then wait for a person.
2. Never pay: the system has no payout action. Approval only records a person's answer.
3. Stop every run: step, retry and token limits enforced in code.
4. Resume or replay a run from a saved point.
5. Compare three versions on the same claims: one agent, one agent that checks its own work, and three agents.

**Not goals:** web interface, server, real claims handling, price checking, photos, fine-tuning, support for several model providers.

**Failure even if it works:** hiding that the paperwork is simulated; claiming the multi-agent version won when the interval includes zero; tuning on the test claims.

## Constraints

- Free. All model calls go to local Ollama. No paid API, and code never calls Claude.
- YAGNI, KISS, Ponytail (full). Test-first.
- Python 3.12+, uv, pytest, ruff. Same layout as `dryrun-v2`.
- Runs on an M3 Pro with 18 GB, so one model is loaded at a time.
- Nothing goes on GitHub without the owner's yes. The owner supplied NHTSA's terms of use: information on its website "is public information and may be freely copied and distributed" (Claude could not open the page to check; it blocks automated requests). So generated claims and result files are committed, with NHTSA credited. The 7.9 MB download is not, because `fetch` gets it.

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

**Checks on the generated statement:** code requires the phrase "the <intended side> of my car" and forbids "the <opposite side> of my car", with three attempts before that crash is skipped. The rule is tied to "my car" because ordinary statements name both sides ("the front of my car hit the back of theirs"). All development claims are read by Claude, and the README says so. They are never described as human-reviewed.

**Sizes (call):** from different crashes, with a fixed seed.

| | Clean | `damage_mismatch` | `story_mismatch` | Each code-found problem | Total |
|---|---|---|---|---|---|
| Development | 10 | 7 | 7 | 2 | 30 |
| Test | 42 | 20 | 20 | 6 | 100 |

Most planted problems are the agent-found kind, because the code-found ones cannot separate the versions.

**If it is too easy (rule fixed in advance):** if the single agent gets at least 13 of the 14 agent-found development claims right and wrongly queries at most 1 of 10 clean ones, both sets are rebuilt once in a harder form: the estimate has one wrong-side part among correct ones, and the statement mentions the wrong side only in passing. Whatever happens after that is reported.

## How a claim runs

```
papers -> extract -> code checks -> investigate -> review -> wait for a person -> end
                                        ^             |
                                        +--sent back--+   at most 2 times
any limit reached -> escalated, waits for a person
```

- **Extractor** (model): reads the papers as text and fills typed fields: dates, amounts, limit, policy number, parts, prior claims.
- **Code checks:** the three rules above, run on the extracted fields. No model.
- **Investigator** (model): reads which side of the insured car the crash report, the statement and each estimated part point to, each with an exact quote. Code compares the sides: a part on another side than the report is a `damage_mismatch`, a statement naming another side is a `story_mismatch`. (Changed in tuning, see `docs/tuning.md`: the model read the sides well but judged them badly.)
- **Reviewer** (model): reads the papers and the investigator's reading. It accepts, or sends the work back with typed reasons: `misread_report`, `misread_statement` or `misread_estimate`.
- **Recommendation** (code): any finding means `query`, none means `pay`. A run that hits a limit is `escalated`.
- **Person:** the graph pauses with LangGraph `interrupt()`. `casefile approve` or `casefile reject` records the answer. Evaluation stops at the pause and never invents an approval.

Agents pass typed Pydantic objects, never free text on its own. Ollama is given the JSON schema. An answer that is invalid, or that quotes something not in the papers, gets one retry, which counts towards the limits, and then the run is escalated. This is the same in every version.

**Limits (call, adjustable only on development claims):** 12 model calls, 2 send-backs, 30,000 tokens per claim, and 2,000 tokens per answer. The claim limits are checked before each model call, so a run can pass the token limit by at most one call.

**State:** LangGraph's SQLite checkpointer, one file, one thread per claim and run.

**Trace:** every result line in `results/<split>/<version>.jsonl` holds its own trace, one entry per step: step, tokens in and out, seconds, outcome, output.

## The versions compared

All use the same papers, model, temperature 0, seed, code checks, retry rule, recommendation rule and limits, and the same wording to describe the problem types.

| Version | What it does |
|---|---|
| `single` | One call returns the extracted fields and the reading of the sides together. Built first. |
| `selfcheck` | `single`, then the same agent is shown its own answer and asked to accept or correct it, at most 2 times. |
| `multi` | The three agents above. |

`selfcheck` is the control. If `multi` beats `single` but not `selfcheck`, the gain came from checking twice, not from having several agents. The investigator's first answer is also scored, from the trace, to separate splitting from reviewing.

**Fair tuning:** at most three prompt revisions, on development claims only, each logged with its score in `docs/tuning.md`. All versions use the same revision, because the only difference between them should be splitting and reviewing.

**Two differences found after the test**, by the final review. They were not intended, the README reports both, and the prompts and results were left as they were:

- At the send-back limit `multi` is escalated, which scores as wrong. `selfcheck` keeps its last answer. The report also gives the score for `multi` under the second rule.
- The reviewer gives its verdict before its reasons. `selfcheck` gives its verdict after its corrected reading.

## Models (call)

`qwen3.5:9b` for every agent, with thinking off. `gemma3:12b` only writes statements, so the model being tested did not write its own test.

## Measuring

- **Main number:** share of the 40 test claims with an agent-found problem that were *right*, meaning the findings are exactly the planted problem and nothing else. Reporting every type does not score.
- **Next to it, always:** share of the 42 clean claims wrongly queried.
- **Escalations:** a planted claim that is escalated counts as not caught, and a clean one as wrongly queried. The number of escalations is reported separately.
- **Also:** results per problem type, extraction accuracy per field, send-backs, calls, tokens and seconds per claim.
- **Comparison:** paired differences `multi` - `single` and `multi` - `selfcheck`, each with a 95% bootstrap interval over claims. 40 claims is still a small test, and the README says so.
- **Cost:** tokens per claim are measured and charted. A money figure is an estimate from one published hosted price, cited with its date.

## Commands

`casefile fetch`, `casefile build`, `casefile run --version single|selfcheck|multi --split dev|test`, `casefile approve|reject <thread>`, `casefile replay <thread>`, `casefile report`.

## Done means

- 100 test claims run through all three versions, each with its traced path.
- One run replayed from a mid-run checkpoint reaches the same recommendation and problem types.
- A test with a scripted model shows a send-back that still finishes, and one that loops until the limit stops it. The real number of send-backs is reported, even if it is zero.
- Tests show that no path reaches the end without a person's answer.
- `casefile report` writes the results table and cost chart, and every README number comes from it.
- CI runs lint and all tests that need no model.

## Left to the builder

Module layout, prompt wording, parts lists and price ranges, chart style. Prefer few files.
