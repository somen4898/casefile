import io
import json
import urllib.error
import urllib.request

import pytest
from scripted import ACCEPT, CLEAN, DAMAGE, FIELDS, PAPERS, Scripted, answer, reject

from casefile import cli, llm, run
from casefile.models import Claim


@pytest.fixture(autouse=True)
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "claims").mkdir()
    claims = [
        Claim(
            id=f"dev-{n:03}",
            split="dev",
            caseid=str(n),
            side="back",
            planted=None,
            papers=PAPERS,
            truth=FIELDS,
        )
        for n in (1, 2)
    ]
    lines = "".join(c.model_dump_json() + "\n" for c in claims)
    (tmp_path / "claims" / "dev.jsonl").write_text(lines)
    return tmp_path


def results(version="single"):
    return [json.loads(x) for x in open(f"results/dev/{version}.jsonl").read().splitlines()]


def test_a_result_line_says_what_happened():
    replies = [FIELDS, CLEAN, reject(), DAMAGE, ACCEPT]
    run.run_split("multi", "dev", Scripted(*replies, FIELDS, CLEAN, ACCEPT))
    first, second = results("multi")
    steps = first.pop("trace")
    assert first == {
        "claim": "dev-001",
        "version": "multi",
        "recommendation": "query",
        "problems": ["damage_mismatch"],
        "first_findings": [],
        "fields": FIELDS,
        "sendbacks": 1,
        "calls": 5,
        "tokens_in": 45,
        "tokens_out": 5,
        "seconds": 2.5,
        "escalated": None,
        "path": ["extract", "check", "investigate", "review", "investigate", "review"],
    }
    assert [s["step"] for s in steps] == first["path"]
    assert second["claim"] == "dev-002" and second["recommendation"] == "pay"


def test_first_findings_skip_invalid_answers():
    run.run_split("single", "dev", Scripted("not json", answer(DAMAGE), answer()))
    assert results()[0]["first_findings"] == ["damage_mismatch"]


def test_an_escalated_claim_has_no_first_findings_and_says_why():
    run.run_split("single", "dev", Scripted("x", "x", answer()))
    first = results()[0]
    assert first["first_findings"] == [] and first["fields"] is None
    assert first["escalated"] == "two invalid answers"


def test_rerunning_skips_finished_claims_and_says_so(capsys):
    run.run_split("single", "dev", Scripted(answer(), answer()))
    before = results()
    capsys.readouterr()
    run.run_split("single", "dev", Scripted())
    assert results() == before
    assert "results/dev/single.jsonl already has every claim" in capsys.readouterr().out


def test_a_stopped_run_continues_where_it_was():
    down = llm.Unreachable("Ollama is not reachable")
    with pytest.raises(llm.Unreachable):
        run.run_split("multi", "dev", Scripted(FIELDS, CLEAN, ACCEPT, FIELDS, down))
    assert [r["claim"] for r in results("multi")] == ["dev-001"]
    model = Scripted(CLEAN, ACCEPT)
    run.run_split("multi", "dev", model)
    assert [r["claim"] for r in results("multi")] == ["dev-001", "dev-002"]
    assert results("multi")[1]["path"] == ["extract", "check", "investigate", "review"]


def test_deleting_the_results_starts_over(project):
    run.run_split("single", "dev", Scripted(answer(), answer()))
    (project / "results/dev/single.jsonl").unlink()
    run.run_split("single", "dev", Scripted(answer(DAMAGE), answer(DAMAGE)))
    assert [r["recommendation"] for r in results()] == ["query", "query"]


def test_the_first_decision_stands():
    run.run_split("single", "dev", Scripted(answer(), answer()))
    assert run.decision("single-dev-001") is None
    run.decide("single-dev-001", "reject")
    with pytest.raises(ValueError, match="already answered"):
        run.decide("single-dev-001", "approve")
    assert run.decision("single-dev-001") == "reject"
    assert run.decision("single-dev-002") is None


@pytest.mark.parametrize("thread", ["single-dev-009", "multi-dev-001", "nonsense"])
def test_deciding_an_unknown_claim_is_refused(project, thread):
    run.run_split("single", "dev", Scripted(answer(), answer()))
    with pytest.raises(ValueError, match="no run called"):
        run.decide(thread, "approve")
    assert not (project / "runs/dev/multi.sqlite").exists()


def test_replay_repeats_the_last_findings_step_without_touching_the_run():
    replies = [FIELDS, CLEAN, reject(), DAMAGE, ACCEPT]
    run.run_split("multi", "dev", Scripted(*replies, FIELDS, CLEAN, ACCEPT))
    model = Scripted(DAMAGE, ACCEPT)
    before, after = run.replay("multi-dev-001", model)
    assert before == after == {"recommendation": "query", "problems": ["damage_mismatch"]}
    assert "look at the hood" in model.prompts[0]
    different = run.replay("multi-dev-001", Scripted(CLEAN, ACCEPT))
    assert different[0] == before and different[1]["recommendation"] == "pay"
    assert run.replay("multi-dev-001", Scripted(DAMAGE, ACCEPT))[0] == before
    run.decide("multi-dev-001", "approve")


def test_the_adapter_reports_a_dead_server(monkeypatch):
    monkeypatch.setattr(llm, "URL", "http://localhost:9")
    with pytest.raises(llm.Unreachable, match="http://localhost:9"):
        llm.Ollama("m").complete("s", "p")


def test_the_adapter_sends_the_schema_and_reads_the_counts(monkeypatch):
    sent = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def read(self):
            answer = {"message": {"content": "{}"}, "prompt_eval_count": 7, "eval_count": 3}
            return json.dumps(answer).encode()

    def urlopen(request, timeout):
        sent.update(json.loads(request.data))
        return Response()

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    reply = llm.Ollama("qwen3.5:9b").complete("s", "p", {"type": "object"})
    assert (reply.text, reply.tokens_in, reply.tokens_out) == ("{}", 7, 3)
    assert sent["format"] == {"type": "object"} and sent["think"] is False
    options = {"temperature": 0, "seed": 0, "num_ctx": 16384, "num_predict": 2000}
    assert sent["options"] == options


def test_the_command_says_ollama_is_down(monkeypatch, capsys):
    monkeypatch.setattr(llm, "URL", "http://localhost:9")
    with pytest.raises(SystemExit) as stop:
        cli.main(["run", "--version", "single", "--split", "dev"])
    assert "Ollama is not reachable" in str(stop.value.code)


def test_the_command_passes_on_what_ollama_refused(monkeypatch):
    def urlopen(request, timeout):
        body = io.BytesIO(b'{"error":"model \'qwen3.5:9b\' not found"}')
        raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, body)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(SystemExit) as stop:
        cli.main(["run", "--version", "single", "--split", "dev"])
    assert "model 'qwen3.5:9b' not found" in str(stop.value.code)
    assert results() == []


def test_the_command_refuses_an_unknown_claim():
    with pytest.raises(SystemExit) as stop:
        cli.main(["approve", "single-dev-009"])
    assert "no run called" in str(stop.value.code)
