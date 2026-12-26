import re
from collections import Counter

import pytest

from casefile import claims
from casefile.llm import Reply
from casefile.models import Crash

OPPOSITE = {"front": "back", "back": "front", "left": "right", "right": "left"}
PHRASE = re.compile(r"the (front|back|left side|right side) of my car")


class Writer:
    """Uses the phrase it is asked for, except for the crash named `broken`."""

    def __init__(self, broken=None):
        self.broken, self.calls = broken, 0

    def complete(self, system, prompt, schema=None):
        if self.broken and self.broken in prompt:
            self.calls += 1
            return Reply("Something happened.", 1, 1, 0.0)
        return Reply(f"The other car hit {PHRASE.search(prompt).group()}.", 1, 1, 0.0)


def crashes(n=200):
    sides = ["front", "back", "left", "right"]
    return [
        Crash(
            caseid=str(i),
            year=2022,
            month=i % 12 + 1,
            make="HONDA",
            model="Civic",
            model_year="2015",
            side=sides[i % 4],
            summary=f"Crash-{i:03}: V1 and V2 made contact.",
        )
        for i in range(n)
    ]


@pytest.fixture(scope="module")
def built():
    return claims.build(crashes(), Writer())


def part_sides(claim):
    return [next(s for s in claims.PARTS if p in claims.PARTS[s]) for p in claim.truth.parts]


def test_mix(built):
    mix = Counter((c.split, c.planted) for c in built)
    assert mix == {
        ("dev", None): 10,
        ("dev", "damage_mismatch"): 7,
        ("dev", "story_mismatch"): 7,
        ("dev", "expired_policy"): 2,
        ("dev", "over_limit"): 2,
        ("dev", "duplicate_claim"): 2,
        ("test", None): 42,
        ("test", "damage_mismatch"): 20,
        ("test", "story_mismatch"): 20,
        ("test", "expired_policy"): 6,
        ("test", "over_limit"): 6,
        ("test", "duplicate_claim"): 6,
    }
    assert len({c.caseid for c in built}) == 130
    assert len({c.id for c in built}) == 130


def broken_rules(claim):
    t = claim.truth
    rules = {
        "expired_policy": not t.policy_start <= t.crash_date <= t.policy_end,
        "over_limit": t.amount > t.limit,
        "duplicate_claim": any(
            (p.policy_number, p.crash_date, p.amount) == (t.policy_number, t.crash_date, t.amount)
            for p in t.prior_claims
        ),
        "damage_mismatch": OPPOSITE[claim.side] in part_sides(claim),
        "story_mismatch": claims.phrase(OPPOSITE[claim.side]) in claim.papers,
    }
    return [name for name, broken in rules.items() if broken]


def test_each_claim_has_its_planted_problem_and_no_other(built):
    for claim in built:
        assert broken_rules(claim) == ([claim.planted] if claim.planted else [])


def test_every_claim_has_a_prior_claim_so_having_one_gives_nothing_away(built):
    assert all(c.truth.prior_claims for c in built)


def test_papers_show_every_true_field(built):
    for claim in built:
        t = claim.truth
        shown = [t.policy_number, t.policy_start, t.policy_end, t.crash_date, *t.parts]
        assert all(str(value) in claim.papers for value in shown)
        assert f"${t.limit:,}" in claim.papers and f"${t.amount:,}" in claim.papers


def test_amount_is_the_sum_of_the_parts(built):
    for claim in built:
        estimate = claim.papers.split("REPAIR ESTIMATE")[1].split("Total")[0]
        prices = [int(p.replace(",", "")) for p in re.findall(r"\$([\d,]+)", estimate)]
        assert len(prices) == 3 and sum(prices) == claim.truth.amount


def test_papers_hide_the_answer(built):
    names = {c.planted for c in built if c.planted} | {"DAMPLANE", "mismatch", "simulated"}
    assert not [c.id for c in built if any(name in c.papers for name in names)]


def test_same_seed_same_claims(built):
    assert claims.build(crashes(), Writer()) == built


@pytest.mark.parametrize(
    ("text", "side", "ok"),
    [
        ("The front of my car hit the back of their car.", "front", True),
        ("The front of my car hit the back of their car.", "back", False),
        ("They hit the front of my car, then the back of my car.", "front", False),
        ("They hit me.", "front", False),
        ("I was turning left when he hit the right side of my car.", "right", True),
        ("My car impacted the front of my car.", "front", False),
        ("My vehicle contacted the front of my car.", "front", False),
        ("My car stopped. The damage was to the front of my car.", "front", True),
        ("He hit me from behind. The damage was to the front of my car.", "front", False),
        ("He hit me from behind. The damage was to the back of my car.", "back", True),
    ],
)
def test_statement_ok(text, side, ok):
    assert claims.statement_ok(text, side) is ok


def test_a_crash_with_three_bad_statements_is_skipped(built):
    used = built[0].caseid
    writer = Writer(broken=f"Crash-{int(used):03}")
    again = claims.build(crashes(), writer)
    assert writer.calls == 3
    assert used not in {c.caseid for c in again} and len(again) == 130


def test_hard_damage_mismatch_has_one_wrong_part_among_correct_ones():
    hard = [
        c for c in claims.build(crashes(), Writer(), hard=True) if c.planted == "damage_mismatch"
    ]
    assert len(hard) == 27
    for claim in hard:
        assert Counter(part_sides(claim)) == {claim.side: 2, OPPOSITE[claim.side]: 1}
