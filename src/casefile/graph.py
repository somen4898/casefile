"""The three versions being compared, as LangGraph graphs that share every rule."""

import json
import operator
from typing import Annotated, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import BaseModel, ValidationError, model_validator

from casefile import checks
from casefile.models import Fields, ProblemType, Reading

VERSIONS = ("single", "selfcheck", "multi")
MAX_CALLS = 12
MAX_SENDBACKS = 2
MAX_TOKENS = 30_000

SYSTEM = "You check car insurance claims. Use only the papers you are given. Answer in JSON."
READING_RULES = """The insured car is V1 in the crash report. Read which side of V1 each paper \
points to: front, back, left or right.
- report: the side of V1 that was hit, from the crash report. Reports name both vehicles, so take \
the side of V1 and not the side of V2.
- statement: the side of their own car the driver says was hit or damaged.
- estimate: one entry for each part, with the side of the car that part is on.
Read each paper on its own. The papers may disagree, and you must not correct that. \
Give each side with a quote copied exactly from that paper."""
ACCEPT_RULES = """To accept means every side was read correctly, even if the papers disagree with \
each other. Do not accept only if a side was misread."""
EXTRACT_TASK = """Read the policy, claim form, estimate and prior claims, and fill in the fields. \
Give part names without prices. List every prior claim."""


class Answer(Reading):
    fields: Fields


class Recheck(Reading):
    accept: bool


class Reason(BaseModel):
    code: Literal["misread_report", "misread_statement", "misread_estimate"]
    note: str


class Review(BaseModel):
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
    reading: dict | None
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
        reading=None,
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
    if not state["reading"]:
        return state["code_problems"]
    return state["code_problems"] + checks.side_problems(Reading.model_validate(state["reading"]))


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
        task = READING_RULES
        if state["reasons"]:
            task += (
                f"\n\nYour earlier reading: {json.dumps(state['reading'])}"
                f"\nThe reviewer sent it back: {json.dumps(state['reasons'])}"
                "\nLook again. Change a side only if the papers support it."
            )
        answer, updates = ask(state, "investigate", task, Reading)
        return updates | (_reading(answer) if answer else {})

    def review(state: State):
        task = (
            f"{READING_RULES}\n\nAn investigator has already done this. You are the reviewer: "
            "check the reading against the papers yourself, then accept it or send it back "
            f"with reasons. {ACCEPT_RULES}\nReading: {json.dumps(state['reading'])}"
        )
        answer, updates = ask(state, "review", task, Review)
        if not answer or answer.accept:
            return updates | {"reasons": []}
        if state["sendbacks"] >= MAX_SENDBACKS:
            return updates | {"escalated": "send-back limit"}
        reasons = [r.model_dump() for r in answer.reasons]
        return updates | {"reasons": reasons, "sendbacks": state["sendbacks"] + 1}

    def answer_all(state: State):
        answer, updates = ask(state, "answer", f"{EXTRACT_TASK}\n\n{READING_RULES}", Answer)
        if not answer:
            return updates
        return updates | _reading(answer) | {"fields": answer.fields.model_dump(mode="json")}

    def recheck(state: State):
        task = (
            f"{READING_RULES}\n\nYou have already done this. Check your own reading against the "
            "papers, then accept it, or do not accept and give the corrected reading. "
            f"{ACCEPT_RULES}\nReading: {json.dumps(state['reading'])}"
        )
        answer, updates = ask(state, "recheck", task, Recheck)
        if not answer or answer.accept:
            return updates | {"reasons": []}
        # `reasons` only marks that another look is due; the corrected reading is the message.
        again = [{"code": "corrected"}] if state["sendbacks"] + 1 < MAX_SENDBACKS else []
        corrected = {"reasons": again, "sendbacks": state["sendbacks"] + 1}
        return updates | _reading(answer) | corrected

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


def _reading(answer: Reading) -> dict:
    return {"reading": answer.model_dump(include=set(Reading.model_fields))}


def _parse(text: str, kind: type[BaseModel], papers: str):
    try:
        answer = kind.model_validate_json(text)
    except ValidationError as error:
        return None, "; ".join(f"{e['loc']}: {e['msg']}" for e in error.errors())
    if not isinstance(answer, Reading):
        return answer, ""
    evidence = [answer.report, answer.statement, *answer.estimate]
    bad = checks.bad_quotes([e.quote for e in evidence], papers)
    return answer, f"these quotes are not in the papers: {bad}" if bad else ""
