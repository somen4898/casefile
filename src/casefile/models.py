"""Types shared by every part."""

from datetime import date
from typing import Literal

from pydantic import BaseModel

Side = Literal["front", "back", "left", "right"]
AgentProblem = Literal["damage_mismatch", "story_mismatch"]
ProblemType = Literal["expired_policy", "over_limit", "duplicate_claim"] | AgentProblem


class Crash(BaseModel):
    """One real crash, seen from the insured car (V1)."""

    caseid: str
    year: int
    month: int
    make: str
    model: str
    model_year: str
    side: Side  # where V1 was hit; never shown to an agent
    summary: str


class PriorClaim(BaseModel):
    policy_number: str
    crash_date: date
    amount: int


class Fields(BaseModel):
    """What an agent reads off the papers."""

    policy_number: str
    policy_start: date
    policy_end: date
    limit: int
    crash_date: date
    amount: int
    parts: list[str]
    prior_claims: list[PriorClaim]


class Claim(BaseModel):
    id: str
    split: Literal["dev", "test"]
    caseid: str
    side: Side
    planted: ProblemType | None
    papers: str  # the full text shown to the agents
    truth: Fields


class Evidence(BaseModel):
    quote: str
    side: Side


class Reading(BaseModel):
    """Which side of the insured car each paper points to. Code compares them."""

    report: Evidence
    statement: Evidence
    estimate: list[Evidence]
