"""Run a version over a split. Every run stops at the pause for a person."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Literal

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from casefile import checks, graph
from casefile.models import Claim, Reading

CLAIMS = Path("claims")
RESULTS = Path("results")
RUNS = Path("runs")
READING_STEPS = ("answer", "recheck", "investigate")


def run_split(version: str, split: str, llm) -> None:
    results = RESULTS / split / f"{version}.jsonl"
    checkpoints = RUNS / split / f"{version}.sqlite"
    results.parent.mkdir(parents=True, exist_ok=True)
    if results.exists():
        done = {json.loads(line)["claim"] for line in results.read_text().splitlines()}
    else:
        done = set()
        checkpoints.unlink(missing_ok=True)
    checkpoints.parent.mkdir(parents=True, exist_ok=True)
    lines = (CLAIMS / f"{split}.jsonl").read_text().splitlines()
    todo = [c for c in map(Claim.model_validate_json, lines) if c.id not in done]
    if not todo:
        print(f"{results} already has every claim. Move it away to run them again.")
    with closing(_connect(checkpoints)) as db, results.open("a") as out:
        compiled = graph.compile_graph(version, llm, SqliteSaver(db))
        for number, claim in enumerate(todo, 1):
            config = _config(f"{version}-{claim.id}")
            started = compiled.get_state(config).next
            if started != ("wait",):
                compiled.invoke(None if started else graph.start(claim.papers), config)
            line = _result(claim.id, version, compiled.get_state(config).values)
            out.write(json.dumps(line) + "\n")
            out.flush()
            print(f"{number}/{len(todo)} {claim.id} {line['recommendation']}", flush=True)


def decide(thread: str, answer: Literal["approve", "reject"]) -> None:
    with closing(_connect(_checkpoints(thread))) as db:
        compiled = _compiled(thread, None, db)
        if _state(compiled, thread).next != ("wait",):
            raise ValueError(f"{thread} is already answered or not finished")
        compiled.invoke(Command(resume=answer), _config(thread))


def decision(thread: str) -> str | None:
    with closing(_connect(_checkpoints(thread))) as db:
        return _state(_compiled(thread, None, db), thread).values["decision"]


def replay(thread: str, llm) -> tuple[dict, dict]:
    """Run again from just before the last reading step, on a copy of the checkpoints."""
    with closing(_connect(_checkpoints(thread))) as db, closing(_connect(":memory:")) as copy:
        db.backup(copy)
        compiled = _compiled(thread, llm, copy)
        before = _outcome(_state(compiled, thread).values)
        history = compiled.get_state_history(_config(thread))
        point = next(s for s in history if s.next and s.next[0] in READING_STEPS)
        compiled.invoke(None, point.config)
        return before, _outcome(_state(compiled, thread).values)


def _result(claim_id: str, version: str, state: graph.State) -> dict:
    trace = state["trace"]
    firsts = [t for t in trace if t["step"] in READING_STEPS and t["outcome"] == "ok"]
    return {
        "claim": claim_id,
        "version": version,
        **_outcome(state),
        "first_findings": checks.side_problems(Reading.model_validate(firsts[0]["output"]))
        if firsts
        else [],
        "fields": state["fields"],
        "sendbacks": state["sendbacks"],
        "calls": state["calls"],
        "tokens_in": sum(t["tokens_in"] for t in trace),
        "tokens_out": sum(t["tokens_out"] for t in trace),
        "seconds": round(sum(t["seconds"] for t in trace), 2),
        "escalated": state["escalated"],
        "path": [t["step"] for t in trace],
        "trace": trace,
    }


def _outcome(state: graph.State) -> dict:
    return {"recommendation": state["recommendation"], "problems": graph.problems(state)}


def _checkpoints(thread: str) -> Path:
    version, _, claim_id = thread.partition("-")
    path = RUNS / claim_id.partition("-")[0] / f"{version}.sqlite"
    if not path.exists():
        raise ValueError(f"no run called {thread}")
    return path


def _connect(path: Path | str) -> sqlite3.Connection:
    # LangGraph saves from worker threads and does its own locking.
    return sqlite3.connect(path, check_same_thread=False)


def _compiled(thread: str, llm, db: sqlite3.Connection):
    return graph.compile_graph(thread.partition("-")[0], llm, SqliteSaver(db))


def _state(compiled, thread: str):
    state = compiled.get_state(_config(thread))
    if not state.values:
        raise ValueError(f"no run called {thread}")
    return state


def _config(thread: str) -> dict:
    return {"configurable": {"thread_id": thread}}
