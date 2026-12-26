"""Score each version's results and write REPORT.md."""

import json
import random
from collections import Counter
from math import ceil
from pathlib import Path
from typing import get_args

from casefile.graph import VERSIONS
from casefile.models import AgentProblem, Claim, Fields, ProblemType

RESAMPLES = 100_000
# US dollars per million tokens for the same model, hosted. Every run here was local and free.
PRICE_IN, PRICE_OUT = 0.10, 0.15
PRICE_SOURCE = "[DeepInfra's price](https://deepinfra.com/Qwen/Qwen3.5-9B) on 2026-12-26"


def right(claim: Claim, result: dict) -> bool:
    """Exactly the planted problem and nothing else; a clean claim needs no problems."""
    expected = {claim.planted} if claim.planted else set()
    return not result["escalated"] and set(result["problems"]) == expected


def paired_interval(a: list[bool], b: list[bool], seed: int = 0) -> tuple[float, float, float]:
    """Mean of a - b over the same claims, with 95% bootstrap bounds."""
    diffs = [x - y for x, y in zip(a, b, strict=True)]
    n = len(diffs)
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(diffs, k=n)) / n for _ in range(RESAMPLES))
    return sum(diffs) / n, means[RESAMPLES * 25 // 1000], means[RESAMPLES * 975 // 1000 - 1]


def _share(flags: list[bool]) -> str:
    n, total = sum(flags), len(flags)
    return f"{n}/{total} ({n / total:.0%})" if total else "0/0"


def _table(header: list[str], rows: list[list]) -> list[str]:
    lines = [header, ["---"] * len(header), *rows]
    return ["| " + " | ".join(map(str, line)) + " |" for line in lines]


def _key(name: str, value):
    if name == "parts":
        return sorted(value)
    if name == "prior_claims":
        return sorted((p.policy_number, p.crash_date, p.amount) for p in value)
    return value


def _field_right(claim: Claim, result: dict, name: str) -> bool:
    if result["fields"] is None:
        return False
    read = Fields.model_validate(result["fields"])
    return _key(name, getattr(read, name)) == _key(name, getattr(claim.truth, name))


def _results(path: Path, claims: list[Claim]) -> list[dict]:
    """One result per claim, in the order of the claims."""
    if not path.exists():
        raise ValueError(f"missing results file: {path}")
    rows = {row["claim"]: row for row in map(json.loads, path.read_text().splitlines())}
    missing = [c.id for c in claims if c.id not in rows]
    if missing:
        raise ValueError(f"{path} has no result for: {', '.join(missing)}")
    return [rows[c.id] for c in claims]


def write(split: str, claims_dir: Path = Path("claims"), out: Path = Path("results")) -> None:
    text = (claims_dir / f"{split}.jsonl").read_text()
    claims = [Claim.model_validate_json(line) for line in text.splitlines()]
    runs = {v: _results(out / split / f"{v}.jsonl", claims) for v in VERSIONS}

    def rights(rows: list[dict], *planted: str | None) -> list[bool]:
        return [right(c, r) for c, r in zip(claims, rows) if c.planted in planted]

    agent = get_args(AgentProblem)

    def main_row(name: str, rows: list[dict]) -> list[str]:
        wrong = [not ok for ok in rights(rows, None)]
        return [name, _share(rights(rows, *agent)), _share(wrong)]

    main = [main_row(v, rows) for v, rows in runs.items()]
    multi = runs["multi"]
    last = [r | {"escalated": None} if r["escalated"] == "send-back limit" else r for r in multi]
    kept = [main_row("multi", multi), main_row("multi, last answer kept", last)]

    differences = []
    for other in ("single", "selfcheck"):
        row = [f"multi - {other}"]
        for a, b in [
            (rights(multi, *agent), rights(runs[other], *agent)),
            # Swapped, because being wrong on a clean claim is what this column counts.
            (rights(runs[other], None), rights(multi, None)),
        ]:
            mean, low, high = paired_interval(a, b)
            row += [f"{mean * 100:+.0f}", f"{low * 100:+.0f} to {high * 100:+.0f}"]
        differences.append(row)

    types = [t for part in get_args(ProblemType) for t in (get_args(part) or (part,))]
    by_type = [[t, *(_share(rights(rows, t)) for rows in runs.values())] for t in types]

    review = []
    for name, planted in [("planted", agent), ("clean", (None,))]:
        moves = Counter(
            (set(r["first_findings"]) == ({c.planted} if c.planted else set()), right(c, r))
            for c, r in zip(claims, runs["multi"])
            if c.planted in planted
        )
        order = [(True, True), (True, False), (False, True), (False, False)]
        review.append([name, *(moves[move] for move in order)])

    fields = [
        [name, *(_share([_field_right(c, r, name) for c, r in zip(claims, runs[v])]) for v in runs)]
        for name in Fields.model_fields
    ]

    stops = [
        [v, sum(bool(r["escalated"]) for r in rows), sum(r["sendbacks"] for r in rows)]
        for v, rows in runs.items()
    ]

    def mean_of(rows: list[dict], *keys: str) -> float:
        return sum(r[k] for r in rows for k in keys) / len(rows)

    tokens = [round(mean_of(rows, "tokens_in", "tokens_out")) for rows in runs.values()]
    costs = []
    for (v, rows), n in zip(runs.items(), tokens):
        # Dollars per million tokens, so a thousand claims is a thousandth of tokens x price.
        price = mean_of(rows, "tokens_in") * PRICE_IN + mean_of(rows, "tokens_out") * PRICE_OUT
        calls, seconds = mean_of(rows, "calls"), mean_of(rows, "seconds")
        costs.append([v, f"{calls:.1f}", n, f"{seconds:.1f}", f"${price / 1000:.2f}"])

    lines = [
        f"# Results: {split} claims",
        "",
        "Three versions checked the same claims: `single` is one agent, `selfcheck` is one agent",
        "that checks its own work, and `multi` is three agents with a review step.",
        "",
        "## Main result",
        "",
        "- Caught right: of claims with a planted problem that only an agent can find, how many",
        "  were reported as exactly that problem and nothing else. Higher is better.",
        "- Wrongly queried: of claims with nothing wrong, how many were flagged or gave up.",
        "  Lower is better.",
        "",
        "<!-- results -->",
        *_table(["Version", "Caught right", "Clean claims wrongly queried"], main),
        "<!-- /results -->",
        "",
        "## Is the difference real?",
        "",
        "How many more planted problems `multi` caught right, and how many more clean claims it",
        "wrongly queried, in percentage points on the same claims. The 95% intervals show how much",
        "luck could move those numbers. If one includes zero, this test cannot tell the two versions",
        "apart on that number.",
        "",
        *_table(
            ["Comparison", "Caught right", "95% interval", "Wrongly queried", "95% interval"],
            differences,
        ),
        "",
        "## If the last answer had been kept",
        "",
        "At the send-back limit `multi` hands the claim over unfinished, which counts as wrong.",
        "At its own limit `selfcheck` keeps its last answer, which can still be right. This is what",
        "`multi` would score under the rule `selfcheck` had. It was worked out after the test.",
        "",
        *_table(["Version", "Caught right", "Clean claims wrongly queried"], kept),
        "",
        "## Each problem type",
        "",
        "Claims with this problem that were reported as exactly that problem.",
        "",
        *_table(["Problem", *VERSIONS], by_type),
        "",
        "## What the review changed",
        "",
        "The first answer of the investigating agent in `multi`, against the end of the run.",
        "Planted means claims with a problem that only an agent can find.",
        "",
        *_table(["Claims", "Stayed right", "Right, then lost", "Fixed", "Stayed wrong"], review),
        "",
        "## Reading the papers",
        "",
        "How often each detail was copied correctly from the papers. No answer counts as wrong.",
        "",
        *_table(["Detail", *VERSIONS], fields),
        "",
        "## Giving up and sending back",
        "",
        "Escalated: claims handed to a person unfinished. Send-backs: times the reviewer returned",
        "the work, or `selfcheck` corrected its own answer, over all claims.",
        "",
        *_table(["Version", "Escalated", "Send-backs"], stops),
        "",
        "## Cost per claim",
        "",
        "Averages. Calls are requests to the model, tokens are the pieces of text it read and",
        "wrote, and seconds are the time taken. The runs were local and free: the last column",
        f"estimates the same tokens at {PRICE_SOURCE},",
        f"${PRICE_IN:.2f} per million tokens read and ${PRICE_OUT:.2f} per million written.",
        "",
        *_table(["Version", "Calls", "Tokens", "Seconds", "Hosted, per 1,000 claims"], costs),
        "",
        "```mermaid",
        "xychart-beta",
        '    title "Mean tokens per claim"',
        f"    x-axis [{', '.join(VERSIONS)}]",
        f'    y-axis "Tokens" 0 --> {ceil(max(tokens) * 1.1)}',
        f"    bar [{', '.join(map(str, tokens))}]",
        "```",
    ]
    (out / split / "REPORT.md").write_text("\n".join(lines) + "\n")
