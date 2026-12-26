import json
from datetime import date

import pytest

from casefile import report
from casefile.models import Claim, Fields, PriorClaim


@pytest.fixture(autouse=True)
def fewer_resamples(monkeypatch):
    monkeypatch.setattr(report, "RESAMPLES", 1_000)


TRUTH = Fields(
    policy_number="P-1",
    policy_start=date(2022, 1, 1),
    policy_end=date(2022, 12, 31),
    limit=5000,
    crash_date=date(2022, 6, 1),
    amount=900,
    parts=["rear bumper", "trunk lid"],
    prior_claims=[
        PriorClaim(policy_number="P-1", crash_date=date(2022, 2, 1), amount=100),
        PriorClaim(policy_number="P-1", crash_date=date(2022, 3, 1), amount=200),
    ],
)
PLANTED = {
    "d": "damage_mismatch",
    "s": "story_mismatch",
    "c1": None,
    "c2": None,
    "e": "expired_policy",
}


def claim(id, planted):
    return Claim(
        id=id,
        split="dev",
        caseid=id,
        side="back",
        planted=planted,
        papers="",
        truth=TRUTH,
    )


def result(id, version, problems=(), **changes):
    row = {
        "claim": id,
        "version": version,
        "recommendation": "query" if problems else "pay",
        "problems": list(problems),
        "first_findings": [],
        "fields": TRUTH.model_dump(mode="json"),
        "sendbacks": 0,
        "calls": 1,
        "tokens_in": 80,
        "tokens_out": 20,
        "seconds": 2.0,
        "escalated": None,
        "path": [],
    }
    return row | changes


def jsonl(path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(line + "\n" for line in lines))


def build(tmp_path, rows):
    claims = [claim(i, p).model_dump_json() for i, p in PLANTED.items()]
    jsonl(tmp_path / "claims" / "dev.jsonl", claims)
    for version, versions_rows in rows.items():
        path = tmp_path / "results" / "dev" / f"{version}.jsonl"
        jsonl(path, [json.dumps(r) for r in versions_rows])


def example():
    """single: d right; selfcheck: nothing right, queries both clean; multi: d and s right."""
    found = {
        "single": {"d": ["damage_mismatch"], "e": ["expired_policy"]},
        "selfcheck": {"c1": ["story_mismatch"]},
        "multi": {"d": ["damage_mismatch"], "s": ["story_mismatch"], "e": ["expired_policy"]},
    }
    rows = {v: [result(i, v, f.get(i, [])) for i in PLANTED] for v, f in found.items()}
    escalated = {"escalated": "call limit", "recommendation": "escalated", "fields": None}
    rows["selfcheck"][3] = result("c2", "selfcheck", **escalated)
    reordered = TRUTH.model_dump(mode="json")
    reordered["parts"].reverse()
    reordered["prior_claims"].reverse()
    reordered["limit"] = 1
    rows["multi"][0] |= {"first_findings": ["damage_mismatch"], "fields": reordered}
    rows["multi"][1] |= {"sendbacks": 2, "calls": 6, "tokens_in": 500, "seconds": 7.0}
    return rows


def write(tmp_path):
    report.write("dev", tmp_path / "claims", tmp_path / "results")
    return (tmp_path / "results" / "dev" / "REPORT.md").read_text()


def test_reporting_both_mismatch_types_is_not_right():
    both = result("d", "single", ["damage_mismatch", "story_mismatch"])
    assert report.right(claim("d", "damage_mismatch"), result("d", "single", ["damage_mismatch"]))
    assert not report.right(claim("d", "damage_mismatch"), both)
    assert report.right(claim("c1", None), result("c1", "single"))


def test_escalated_planted_claim_is_not_right():
    row = result("d", "single", ["damage_mismatch"], escalated="call limit")
    assert report.right(claim("d", "damage_mismatch"), row) is False


def test_escalated_clean_claim_counts_as_wrongly_queried(tmp_path):
    rows = example()
    rows["single"][2] = result("c1", "single", escalated="call limit")
    build(tmp_path, rows)
    assert "| single | 1/2 (50%) | 1/2 (50%) |" in write(tmp_path)


def test_main_table_numbers(tmp_path):
    build(tmp_path, example())
    table = write(tmp_path).split("<!-- results -->\n")[1].split("\n<!-- /results -->")[0]
    assert table.splitlines()[2:] == [
        "| single | 1/2 (50%) | 0/2 (0%) |",
        "| selfcheck | 0/2 (0%) | 2/2 (100%) |",
        "| multi | 2/2 (100%) | 0/2 (0%) |",
    ]


def test_other_numbers(tmp_path):
    build(tmp_path, example())
    text = write(tmp_path)
    assert "| multi - single | +50 | +0 to +100 | +0 | +0 to +0 |" in text
    assert "| multi - selfcheck | +100 | +100 to +100 | -100 | -100 to -100 |" in text
    assert "| expired_policy | 1/1 (100%) | 0/1 (0%) | 1/1 (100%) |" in text
    assert "| planted | 1 | 0 | 1 | 0 |" in text
    assert "| clean | 2 | 0 | 0 | 0 |" in text
    assert "| limit | 5/5 (100%) | 4/5 (80%) | 4/5 (80%) |" in text
    assert "| parts | 5/5 (100%) | 4/5 (80%) | 5/5 (100%) |" in text
    assert "| prior_claims | 5/5 (100%) | 4/5 (80%) | 5/5 (100%) |" in text
    assert "| selfcheck | 1 | 0 |" in text
    assert "| multi | 0 | 2 |" in text
    assert "| multi | 2.0 | 184 | 3.0 | $0.02 |" in text
    assert "bar [100, 100, 184]" in text


def test_a_right_first_answer_lost_in_review_is_counted(tmp_path):
    rows = example()
    lost = {"first_findings": ["damage_mismatch"], "escalated": "send-back limit"}
    rows["multi"][0] = result("d", "multi", ["damage_mismatch"], **lost)
    rows["multi"][2] = result("c1", "multi", ["story_mismatch"], first_findings=["story_mismatch"])
    build(tmp_path, rows)
    text = write(tmp_path)
    assert "| planted | 0 | 1 | 1 | 0 |" in text
    assert "| clean | 1 | 0 | 0 | 1 |" in text
    assert "| multi | 1/2 (50%) | 1/2 (50%) |" in text
    assert "| multi, last answer kept | 2/2 (100%) | 1/2 (50%) |" in text


def test_keeping_the_last_answer_only_forgives_the_sendback_limit(tmp_path):
    rows = example()
    rows["multi"][2] = result("c1", "multi", escalated="two invalid answers")
    build(tmp_path, rows)
    assert "| multi, last answer kept | 2/2 (100%) | 1/2 (50%) |" in write(tmp_path)


def test_paired_interval():
    assert report.paired_interval([True, False], [True, False]) == (0, 0, 0)
    assert report.paired_interval([True] * 3, [False] * 3) == (1, 1, 1)


def test_writing_twice_gives_identical_bytes(tmp_path):
    build(tmp_path, example())
    path = tmp_path / "results" / "dev" / "REPORT.md"
    write(tmp_path)
    first = path.read_bytes()
    write(tmp_path)
    assert path.read_bytes() == first


def test_missing_version_file_is_named(tmp_path):
    rows = example()
    del rows["selfcheck"]
    build(tmp_path, rows)
    with pytest.raises(ValueError, match="selfcheck.jsonl"):
        write(tmp_path)


def test_missing_claim_is_named(tmp_path):
    rows = example()
    del rows["multi"][3]
    build(tmp_path, rows)
    with pytest.raises(ValueError, match="multi.*c2"):
        write(tmp_path)
