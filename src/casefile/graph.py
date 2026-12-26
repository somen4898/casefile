"""The three versions being compared, as LangGraph graphs that share every rule."""

import json
import operator
from typing import Annotated, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import BaseModel, Field, ValidationError, model_validator

from casefile import checks
from casefile.models import Fields, Finding, ProblemType, Side

VERSIONS = ("single", "selfcheck", "multi")
MAX_CALLS = 12
MAX_SENDBACKS = 2
MAX_TOKENS = 30_000

SYSTEM = "You check car insurance claims. Use only the papers you are given. Answer in JSON."
PROBLEM_RULES = """The insured car is V1 in the crash report. Look for two problems. Each is its own \
comparison with the crash report.
- damage_mismatch: compare the repair estimate with the crash report. The estimate lists a part \
from a side of V1 that the crash report does not say was hit.
- story_mismatch: compare the driver's statement with the crash report. The statement says a \
different side of the driver's car was hit than the crash report says for V1.
If the estimate and the statement disagree with each other, report only the one that disagrees \
with the crash report.
First note which side each paper points to. Then give each problem you find with a quote copied \
exactly from the papers that shows it. If there is no problem, give an empty list."""
ACCEPT_RULES = """To accept means the list of findings is right as it stands. An empty list is right \
for a claim without these problems. Do not accept only if a finding must be added, removed or \
given the other type."""
EXTRACT_TASK = """Read the policy, claim form, estimate and prior claims, and fill in the fields. \
Give part names without prices. List every prior claim."""


class Sides(BaseModel):
    """What the papers say, settled before any judgement. Free text here made the model ramble."""

    report_side: Side = Field(description="side of V1 that was hit, from the crash report")
    statement_side: Side = Field(description="side of their own car the driver says was hit")
    estimate_sides: list[Side] = Field(description="sides of the car the estimated parts are on")


class Investigation(Sides):
    findings: list[Finding]


class Answer(Sides):
    fields: Fields
    findings: list[Finding]


class Recheck(Sides):
    accept: bool
    findings: list[Finding]


class Reason(BaseModel):
    code: Literal["missed_problem", "unsupported_finding", "wrong_type"]
    note: str


class Review(Sides):
    accept: bool
    reasons: list[Reason]

    @model_validator(mode="after")
    def _rejection_has_a_reason(self):
        if not self.accept and not self.reasons:
            raise ValueError("a rejection needs at least one reason")
        return self


class State(TypedDict):
    papers: str
    fields: dict | None
    findings: list[dict]
    code_problems: list[ProblemType]
    reasons: list[dict]
    sendbacks: int
    calls: int
    tokens: int
    escalated: str | None
    recommendation: str | None
    decision: str | None
    trace: Annotated[list[dict], operator.add]


def start(papers: str) -> State:
    return State(
        papers=papers,
        fields=None,
        findings=[],
        code_problems=[],
        reasons=[],
        sendbacks=0,
        calls=0,
        tokens=0,
        escalated=None,
        recommendation=None,
        decision=None,
        trace=[],
    )


def problems(state: State) -> list[ProblemType]:
    return list(dict.fromkeys([*state["code_problems"], *(f["type"] for f in state["findings"])]))


def compile_graph(version: str, llm, checkpointer):
    def ask(state: State, step: str, task: str, kind: type[BaseModel]):
        """One model step: limits, call, validation, one retry. Returns the answer and updates."""
        calls, tokens, trace, complaint = state["calls"], state["tokens"], [], ""

        def updates(escalated=None):
            return {"calls": calls, "tokens": tokens, "trace": trace, "escalated": escalated}

        for _ in range(2):
            if calls >= MAX_CALLS:
                return None, updates("call limit")
            if tokens >= MAX_TOKENS:
                return None, updates("token limit")
            prompt = f"{state['papers']}\n\n---\n{task}{complaint}"
            reply = llm.complete(SYSTEM, prompt, kind.model_json_schema())
            calls += 1
            tokens += reply.tokens_in + reply.tokens_out
            answer, error = _parse(reply.text, kind, state["papers"])
            trace.append(
                {
                    "step": step,
                    "tokens_in": reply.tokens_in,
                    "tokens_out": reply.tokens_out,
                    "seconds": round(reply.seconds, 2),
                    "outcome": "invalid" if error else "ok",
                    "output": reply.text if error else answer.model_dump(mode="json"),
                }
            )
            if not error:
                return answer, updates()
            complaint = f"\n\nYour last answer was not valid: {error}\nAnswer again."
        return None, updates("two invalid answers")

    def extract(state: State):
        answer, updates = ask(state, "extract", EXTRACT_TASK, Fields)
        return updates | ({"fields": answer.model_dump(mode="json")} if answer else {})

    def investigate(state: State):
        task = PROBLEM_RULES
        if state["reasons"]:
            task += (
                f"\n\nYour earlier findings: {json.dumps(state['findings'])}"
                f"\nThe reviewer sent them back: {json.dumps(state['reasons'])}"
                "\nLook again. Change your findings only if the papers support it."
            )
        answer, updates = ask(state, "investigate", task, Investigation)
        return updates | (_findings(answer) if answer else {})

    def review(state: State):
        task = (
            f"{PROBLEM_RULES}\n\nAn investigator has already looked. You are the reviewer: "
            "check the findings against the papers yourself, then accept them or send them back "
            f"with reasons. {ACCEPT_RULES}\nFindings: {json.dumps(state['findings'])}"
        )
        answer, updates = ask(state, "review", task, Review)
        if not answer or answer.accept:
            return updates | {"reasons": []}
        if state["sendbacks"] >= MAX_SENDBACKS:
            return updates | {"escalated": "send-back limit"}
        reasons = [r.model_dump() for r in answer.reasons]
        return updates | {"reasons": reasons, "sendbacks": state["sendbacks"] + 1}

    def answer_all(state: State):
        answer, updates = ask(state, "answer", f"{EXTRACT_TASK}\n\n{PROBLEM_RULES}", Answer)
        if not answer:
            return updates
        return updates | _findings(answer) | {"fields": answer.fields.model_dump(mode="json")}

    def recheck(state: State):
        task = (
            f"{PROBLEM_RULES}\n\nYou have already looked. Check your own findings against the "
            "papers, then accept them, or do not accept and give the corrected list. "
            f"{ACCEPT_RULES}\nFindings: {json.dumps(state['findings'])}"
        )
        answer, updates = ask(state, "recheck", task, Recheck)
        if not answer or answer.accept:
            return updates | {"reasons": []}
        # `reasons` only marks that another look is due; the corrected list is the message.
        again = [{"code": "corrected"}] if state["sendbacks"] + 1 < MAX_SENDBACKS else []
        return (
            updates
            | _findings(answer)
            | {
                "reasons": again,
                "sendbacks": state["sendbacks"] + 1,
            }
        )

    def check(state: State):
        found = checks.code_problems(Fields.model_validate(state["fields"]))
        entry = {"step": "check", "tokens_in": 0, "tokens_out": 0, "seconds": 0.0}
        return {"code_problems": found, "trace": [entry | {"outcome": "ok", "output": found}]}

    def recommend(state: State):
        if state["escalated"]:
            return {"recommendation": "escalated"}
        return {"recommendation": checks.recommend(problems(state))}

    def wait(state: State):
        shown = {"recommendation": state["recommendation"], "problems": problems(state)}
        return {"decision": interrupt(shown)}

    def then(node: str, again: str | None = None):
        def route(state: State) -> str:
            if state["escalated"]:
                return "recommend"
            return again if again and state["reasons"] else node

        return route

    # Each version is a list of (step, function, where it can go back to).
    steps = {
        "single": [("answer", answer_all, None), ("check", check, None)],
        "selfcheck": [
            ("answer", answer_all, None),
            ("recheck", recheck, "recheck"),
            ("check", check, None),
        ],
        "multi": [
            ("extract", extract, None),
            ("check", check, None),
            ("investigate", investigate, None),
            ("review", review, "investigate"),
        ],
    }[version]
    graph = StateGraph(State)
    for name, function, _ in steps:
        graph.add_node(name, function)
    graph.add_node("recommend", recommend)
    graph.add_node("wait", wait)
    graph.add_edge(START, steps[0][0])
    following = [name for name, _, _ in steps[1:]] + ["recommend"]
    for (name, _, again), node in zip(steps, following, strict=True):
        targets = {node, "recommend"} | ({again} if again else set())
        graph.add_conditional_edges(name, then(node, again), sorted(targets))
    graph.add_edge("recommend", "wait")
    graph.add_edge("wait", END)
    return graph.compile(checkpointer=checkpointer)


def _findings(answer) -> dict:
    return {"findings": [f.model_dump() for f in answer.findings]}


def _parse(text: str, kind: type[BaseModel], papers: str):
    try:
        answer = kind.model_validate_json(text)
    except ValidationError as error:
        return None, "; ".join(f"{e['loc']}: {e['msg']}" for e in error.errors())
    bad = checks.bad_quotes(getattr(answer, "findings", []), papers)
    return answer, f"these quotes are not in the papers: {bad}" if bad else ""
