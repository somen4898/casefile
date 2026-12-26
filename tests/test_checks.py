from datetime import date
from pathlib import Path

import pytest

from casefile import checks
from casefile.models import Claim, Fields, PriorClaim, Reading

CODE_FOUND = {"expired_policy", "over_limit", "duplicate_claim"}


def fields(**change):
    base = {
        "policy_number": "PN-1",
        "policy_start": date(2022, 1, 1),
        "policy_end": date(2022, 12, 31),
        "limit": 5000,
        "crash_date": date(2022, 6, 1),
        "amount": 3000,
        "parts": ["Hood"],
        "prior_claims": [],
    }
    return Fields(**base | change)


def prior(**change):
    base = {"policy_number": "PN-1", "crash_date": date(2022, 6, 1), "amount": 3000}
    return PriorClaim(**base | change)


@pytest.mark.parametrize(
    ("change", "problems"),
    [
        ({}, []),
        ({"crash_date": date(2023, 1, 1)}, ["expired_policy"]),
        ({"crash_date": date(2021, 12, 31)}, ["expired_policy"]),
        ({"crash_date": date(2022, 12, 31)}, []),
        ({"amount": 5001}, ["over_limit"]),
        ({"amount": 5000}, []),
        ({"prior_claims": [prior()]}, ["duplicate_claim"]),
        ({"prior_claims": [prior(crash_date=date(2022, 5, 1))]}, []),
        ({"prior_claims": [prior(amount=2999)]}, []),
        ({"prior_claims": [prior(policy_number="PN-2")]}, []),
    ],
)
def test_code_problems(change, problems):
    assert checks.code_problems(fields(**change)) == problems


@pytest.mark.parametrize(
    ("quote", "bad"),
    [
        ("Trunk lid: $900", False),
        ("trunk  LID:\n$900", False),
        ("Hood: $900", True),
        ("", True),
        ("  \n", True),
    ],
)
def test_bad_quotes(quote, bad):
    assert checks.bad_quotes([quote], "Estimate\nTrunk lid: $900\n") == ([quote] if bad else [])


@pytest.mark.parametrize(
    ("report", "statement", "estimate", "problems"),
    [
        ("back", "back", ["back", "back"], []),
        ("back", "front", ["back", "back"], ["story_mismatch"]),
        ("back", "back", ["back", "front"], ["damage_mismatch"]),
        ("back", "front", ["front", "front"], ["damage_mismatch", "story_mismatch"]),
        ("back", "back", [], []),
    ],
)
def test_side_problems(report, statement, estimate, problems):
    reading = Reading(
        report={"quote": "r", "side": report},
        statement={"quote": "s", "side": statement},
        estimate=[{"quote": "e", "side": side} for side in estimate],
    )
    assert checks.side_problems(reading) == problems


def test_recommend():
    assert checks.recommend([]) == "pay"
    assert checks.recommend(["over_limit"]) == "query"


@pytest.mark.parametrize("split", ["dev", "test"])
def test_code_rules_find_exactly_what_was_planted(split):
    lines = Path(f"claims/{split}.jsonl").read_text().splitlines()
    assert len(lines) == {"dev": 30, "test": 100}[split]
    for claim in map(Claim.model_validate_json, lines):
        assert checks.code_problems(claim.truth) == [claim.planted] * (claim.planted in CODE_FOUND)
