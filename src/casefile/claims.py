"""Simulated claims built on real crashes. The planted problem is the known answer."""

import random
import re
from datetime import date, timedelta

from casefile.models import Claim, Crash, Fields, PriorClaim, ProblemType, Side

MIX: dict[str, dict[ProblemType | None, int]] = {
    "dev": {
        None: 10,
        "damage_mismatch": 7,
        "story_mismatch": 7,
        "expired_policy": 2,
        "over_limit": 2,
        "duplicate_claim": 2,
    },
    "test": {
        None: 42,
        "damage_mismatch": 20,
        "story_mismatch": 20,
        "expired_policy": 6,
        "over_limit": 6,
        "duplicate_claim": 6,
    },
}
OPPOSITE: dict[Side, Side] = {"front": "back", "back": "front", "left": "right", "right": "left"}
PARTS: dict[Side, dict[str, tuple[int, int]]] = {
    "front": {
        "Front bumper cover": (450, 1100),
        "Hood": (600, 1400),
        "Radiator": (300, 800),
        "Grille": (150, 450),
        "Headlight assembly": (350, 1200),
    },
    "back": {
        "Rear bumper cover": (400, 1000),
        "Trunk lid": (600, 1300),
        "Tail light assembly": (150, 600),
        "Rear body panel": (500, 1200),
        "Rear bumper reinforcement": (200, 500),
    },
    "left": {
        "Left front door": (700, 1500),
        "Left rear door": (700, 1500),
        "Left side mirror": (150, 500),
        "Left rocker panel": (300, 900),
        "Left door glass": (150, 400),
    },
    "right": {
        "Right front door": (700, 1500),
        "Right rear door": (700, 1500),
        "Right side mirror": (150, 500),
        "Right rocker panel": (300, 900),
        "Right door glass": (150, 400),
    },
}
WRITER_SYSTEM = (
    "You write short, natural statements that drivers put on car insurance claim forms. "
    "Reply with the statement only."
)


def phrase(side: Side) -> str:
    return f"the {side}{' side' if side in ('left', 'right') else ''} of my car"


def statement_ok(text: str, side: Side) -> bool:
    text = text.lower()
    if phrase(side) not in text or phrase(OPPOSITE[side]) in text:
        return False
    if side == "front" and "from behind" in text:
        return False
    # The writer sometimes has the car hit itself: "my car impacted the front of my car".
    return not re.search(rf"my (car|vehicle)\b[^.]*{phrase(side)}", text)


def build(crashes: list[Crash], writer, seed: int = 0, hard: bool = False) -> list[Claim]:
    rng = random.Random(seed)
    pool = iter(rng.sample(crashes, len(crashes)))
    built = []
    for split, mix in MIX.items():
        planted = [problem for problem, count in mix.items() for _ in range(count)]
        rng.shuffle(planted)
        for number, problem in enumerate(planted, 1):
            crash, statement = _next_statement(pool, writer, problem, hard)
            built.append(
                _claim(f"{split}-{number:03}", split, crash, problem, statement, rng, hard)
            )
    return built


def _next_statement(pool, writer, problem, hard) -> tuple[Crash, str]:
    for crash in pool:
        side = OPPOSITE[crash.side] if problem == "story_mismatch" else crash.side
        for attempt in range(3):
            prompt = _writer_prompt(crash, side, hard and problem == "story_mismatch", attempt)
            statement = writer.complete(WRITER_SYSTEM, prompt).text.strip()
            if statement_ok(statement, side):
                return crash, statement
    raise ValueError("ran out of crashes")


def _writer_prompt(crash: Crash, side: Side, in_passing: bool, attempt: int) -> str:
    place = "only in passing, near the end" if in_passing else "where you describe the impact"
    return f"""You were driving V1, a {crash.model_year} {crash.make} {crash.model}. \
The other vehicle is V2.

In your statement the damage is to {phrase(side)}. Use exactly the words "{phrase(side)}", \
{place}, in a sentence of its own such as "The damage was to {phrase(side)}." \
Do not say any other part of your own car was hit. If the investigator's account below says \
otherwise, follow this instruction and do not mention the difference.

Investigator's account:
{crash.summary}

Write what happened in the first person, in 3 to 5 plain sentences. Never write "V1" or "V2". \
Do not invent injuries, names, places or speeds.{" Try different wording." * attempt}"""


def _claim(claim_id, split, crash, problem, statement, rng, hard) -> Claim:
    crash_date = date(crash.year, crash.month, rng.randint(1, 28))
    if problem == "expired_policy":
        end = crash_date - timedelta(days=rng.randint(3, 60))
    else:
        end = crash_date + timedelta(days=rng.randint(3, 360))
    start = end - timedelta(days=364)

    wrong = {"damage_mismatch": 1 if hard else 3}.get(problem, 0)
    names = rng.sample(list(PARTS[crash.side]), 3 - wrong)
    names += rng.sample(list(PARTS[OPPOSITE[crash.side]]), wrong)
    rng.shuffle(names)
    all_prices = PARTS[crash.side] | PARTS[OPPOSITE[crash.side]]
    prices = {name: rng.randint(*all_prices[name]) for name in names}
    amount = sum(prices.values())

    if problem == "over_limit":
        limit = (amount - 1) // 500 * 500
    else:
        limit = (amount // 500 + rng.randint(1, 20)) * 500
    policy = f"PN-{rng.randint(100000, 999999)}"
    prior = [
        PriorClaim(
            policy_number=policy,
            crash_date=crash_date - timedelta(days=rng.randint(100, 1500)),
            amount=rng.randint(400, 4000),
        )
        for _ in range(rng.randint(1, 2))
    ]
    if problem == "duplicate_claim":
        prior.append(PriorClaim(policy_number=policy, crash_date=crash_date, amount=amount))
        rng.shuffle(prior)

    truth = Fields(
        policy_number=policy,
        policy_start=start,
        policy_end=end,
        limit=limit,
        crash_date=crash_date,
        amount=amount,
        parts=names,
        prior_claims=prior,
    )
    return Claim(
        id=claim_id,
        split=split,
        caseid=crash.caseid,
        side=crash.side,
        planted=problem,
        papers=_papers(crash, truth, prices, statement),
        truth=truth,
    )


def _papers(crash: Crash, f: Fields, prices: dict[str, int], statement: str) -> str:
    parts = "\n".join(f"{name}: ${price:,}" for name, price in prices.items())
    prior = "\n".join(
        f"Policy {p.policy_number}, crash date {p.crash_date}, amount ${p.amount:,}"
        for p in f.prior_claims
    )
    return f"""POLICY
Policy number: {f.policy_number}
Start date: {f.policy_start}
End date: {f.policy_end}
Limit per claim: ${f.limit:,}
Insured car: {crash.model_year} {crash.make} {crash.model}

CLAIM FORM
Policy number: {f.policy_number}
Crash date: {f.crash_date}
Amount claimed: ${f.amount:,}

DRIVER'S STATEMENT
{statement}

REPAIR ESTIMATE
{parts}
Total: ${f.amount:,}

PRIOR CLAIMS
{prior}

CRASH REPORT (the insured car is V1)
{crash.summary}"""
