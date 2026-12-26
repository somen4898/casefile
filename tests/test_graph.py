import json

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from scripted import (
    ACCEPT,
    CLEAN,
    DAMAGE,
    FIELDS,
    PAPERS,
    Scripted,
    answer,
    reading,
    recheck,
    reject,
)

from casefile import graph

CONFIG = {"configurable": {"thread_id": "t"}}
NO_PROBLEM = {
    "single": [answer()],
    "selfcheck": [answer(), recheck(True)],
    "multi": [FIELDS, CLEAN, ACCEPT],
}


def start(version, *replies, **options):
    llm = Scripted(*replies, **options)
    compiled = graph.compile_graph(version, llm, InMemorySaver())
    compiled.invoke(graph.start(PAPERS), CONFIG)
    return compiled, llm


def state(version, *replies, **options):
    compiled, llm = start(version, *replies, **options)
    return compiled.get_state(CONFIG).values, llm


def steps(values):
    return [t["step"] for t in values["trace"]]


@pytest.mark.parametrize("version", graph.VERSIONS)
def test_every_version_pauses_for_a_person(version):
    compiled, _ = start(version, *NO_PROBLEM[version])
    paused = compiled.get_state(CONFIG)
    assert paused.interrupts and paused.next == ("wait",)
    assert paused.values["recommendation"] == "pay" and paused.values["decision"] is None
    compiled.invoke(Command(resume="approve"), CONFIG)
    done = compiled.get_state(CONFIG)
    assert done.values["decision"] == "approve" and not done.next


@pytest.mark.parametrize("version", graph.VERSIONS)
def test_an_escalated_run_also_waits_for_a_person(version):
    compiled, _ = start(version, "not json", "not json")
    paused = compiled.get_state(CONFIG)
    assert paused.interrupts and paused.next == ("wait",)
    assert paused.values["recommendation"] == "escalated"


@pytest.mark.parametrize("version", graph.VERSIONS)
def test_code_problems_lead_to_query(version):
    late = {"crash_date": "2023-05-01"}
    replies = {
        "single": [answer(**late)],
        "selfcheck": [answer(**late), recheck(True)],
        "multi": [FIELDS | late, CLEAN, ACCEPT],
    }[version]
    values, _ = state(version, *replies)
    assert values["recommendation"] == "query"
    assert graph.problems(values) == ["expired_policy"]


def test_multi_sends_back_and_finishes():
    values, llm = state("multi", FIELDS, CLEAN, reject(), DAMAGE, ACCEPT)
    assert steps(values) == ["extract", "check", "investigate", "review", "investigate", "review"]
    assert "misread_estimate" in llm.prompts[3] and "look at the hood" in llm.prompts[3]
    assert values["sendbacks"] == 1 and values["recommendation"] == "query"
    assert graph.problems(values) == ["damage_mismatch"]


def test_multi_stops_after_two_sendbacks():
    rounds = [CLEAN, reject()] * 3
    values, llm = state("multi", FIELDS, *rounds)
    assert values["recommendation"] == "escalated" and values["escalated"] == "send-back limit"
    assert values["sendbacks"] == 2 and not llm.replies


def test_a_rejection_needs_a_reason():
    values, _ = state("multi", FIELDS, CLEAN, {**reject(), "reasons": []}, ACCEPT)
    assert [t["outcome"] for t in values["trace"]][-2:] == ["invalid", "ok"]


def test_reviewer_sees_the_papers_and_the_reading():
    _, llm = state("multi", FIELDS, CLEAN, ACCEPT)
    assert PAPERS in llm.prompts[2] and json.dumps(CLEAN) in llm.prompts[2]


def test_token_limit_stops_the_next_call():
    values, llm = state("multi", FIELDS, CLEAN, ACCEPT, tokens=graph.MAX_TOKENS // 2)
    assert values["escalated"] == "token limit" and len(llm.prompts) == 2


def test_call_limit_stops_the_next_call(monkeypatch):
    monkeypatch.setattr(graph, "MAX_CALLS", 2)
    values, llm = state("multi", FIELDS, CLEAN, ACCEPT)
    assert values["escalated"] == "call limit" and len(llm.prompts) == 2


INVENTED = {"quote": "Invented.", "side": "back"}


@pytest.mark.parametrize(
    "bad",
    [
        "not json",
        reading(quote="Door: $5"),
        reading() | {"report": INVENTED},
        reading() | {"statement": INVENTED},
    ],
    ids=["not json", "estimate quote", "report quote", "statement quote"],
)
def test_a_bad_answer_gets_one_retry(bad):
    values, llm = state("multi", FIELDS, bad, DAMAGE, ACCEPT)
    assert graph.problems(values) == ["damage_mismatch"]
    assert values["calls"] == 4 and values["tokens"] == 40
    assert "not valid" in llm.prompts[2]


def test_two_bad_answers_escalate():
    values, _ = state("single", "not json", answer(reading(quote=" ")))
    assert values["escalated"] == "two invalid answers"


def test_selfcheck_corrects_its_answer():
    values, llm = state("selfcheck", answer(), recheck(False, DAMAGE), recheck(True))
    assert steps(values) == ["answer", "recheck", "recheck", "check"]
    assert graph.problems(values) == ["damage_mismatch"]
    assert json.dumps(CLEAN) in llm.prompts[1] and json.dumps(DAMAGE) in llm.prompts[2]


def test_selfcheck_keeps_its_answer_when_it_accepts():
    values, _ = state("selfcheck", answer(DAMAGE), recheck(True))
    assert graph.problems(values) == ["damage_mismatch"]


def test_selfcheck_makes_at_most_three_calls():
    values, llm = state("selfcheck", answer(), recheck(False, DAMAGE), recheck(False))
    assert len(llm.prompts) == 3 and values["recommendation"] == "pay"


def test_all_versions_ask_for_the_reading_in_the_same_words():
    for version, first in [("single", 0), ("selfcheck", 0), ("multi", 1)]:
        _, llm = state(version, *NO_PROBLEM[version])
        assert graph.READING_RULES in llm.prompts[first]
