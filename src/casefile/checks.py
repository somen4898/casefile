"""What code can decide without a model."""

from typing import Literal

from casefile.models import Fields, Finding, ProblemType


def code_problems(fields: Fields) -> list[ProblemType]:
    this_claim = (fields.policy_number, fields.crash_date, fields.amount)
    problems: list[ProblemType] = []
    if not fields.policy_start <= fields.crash_date <= fields.policy_end:
        problems.append("expired_policy")
    if fields.amount > fields.limit:
        problems.append("over_limit")
    if any((p.policy_number, p.crash_date, p.amount) == this_claim for p in fields.prior_claims):
        problems.append("duplicate_claim")
    return problems


def bad_quotes(findings: list[Finding], papers: str) -> list[str]:
    text = _plain(papers)
    return [f.quote for f in findings if not _plain(f.quote) or _plain(f.quote) not in text]


def recommend(problems: list[ProblemType]) -> Literal["pay", "query"]:
    return "query" if problems else "pay"


def _plain(text: str) -> str:
    return " ".join(text.lower().split())
