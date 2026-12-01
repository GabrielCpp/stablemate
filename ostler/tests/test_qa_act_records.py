"""What a scenario did to the product, and what came back, lands on the ledger and in the report under its step."""

from __future__ import annotations

import json
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from ostler.qa.drivers import PythonDriver
from ostler.qa.harness_host import load_harness_module
from ostler.qa.report import build_report, render_report
from ostler.qa.session import QaSession

harness = load_harness_module("ostler_qa")
grpc = load_harness_module("ostler_qa_grpc")

STEP = ("s-1-step-1", "create the link")


def _driver(repo: Path, secrets: dict[str, str] | None = None) -> PythonDriver:
    spec = repo / "docs/specs/story-1"
    spec.mkdir(parents=True, exist_ok=True)
    session = QaSession.create(spec, "qa-act-1", "story-1", {}, secret_values=secrets)
    return PythonDriver(session, "cli", {"driver": "cli"}, root=repo, variables={})


def _acts(repo: Path) -> list[dict[str, Any]]:
    log = repo / "docs/specs/story-1/qa/qa-run.ndjson"
    records = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    return [record for record in records if record.get("kind") == "act"]


def _passed() -> dict[str, Any]:
    return {"type": "scenario", "id": "s-1", "status": "passed", "assertions": 0, "failures": 0}


def _in_step(*records: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {"type": "step_start", "id": STEP[0], "label": STEP[1]},
        *records,
        {"type": "step_end", "id": STEP[0], "label": STEP[1]},
        _passed(),
    ]


def test_an_act_inside_a_step_lands_on_the_ledger_with_what_was_sent_and_what_came_back(repo: Path) -> None:
    driver = _driver(repo)
    act: dict[str, Any] = {
        "type": "act",
        "act": "http",
        "summary": "POST http://127.0.0.1:8099/v1/links → 201",
        "sent": '{"name": "acme"}',
        "got": '{"id": "lnk-42"}',
        "at_ms": 1200,
    }

    _ = driver._grade("s-1", [], _in_step(act), "", 0, timed_out=False)

    [record] = _acts(repo)
    kept = {key: record.get(key) for key in ("scenario", "act", "summary", "sent", "got", "at_ms", "step", "step_label")}
    assert kept == {
        "scenario": "s-1",
        "act": "http",
        "summary": "POST http://127.0.0.1:8099/v1/links → 201",
        "sent": '{"name": "acme"}',
        "got": '{"id": "lnk-42"}',
        "at_ms": 1200,
        "step": STEP[0],
        "step_label": STEP[1],
    }
    assert "got_file" not in record


def test_a_secret_an_act_carried_is_redacted_on_the_ledger_and_in_its_file(repo: Path) -> None:
    driver = _driver(repo, secrets={"api_token": "tok-SECRET-9"})
    long_output = "\n".join(f"line {n} tok-SECRET-9" for n in range(400))
    act: dict[str, Any] = {"type": "act", "act": "command", "summary": "tool --token tok-SECRET-9 → exit 0", "got": long_output}

    _ = driver._grade("s-1", [], _in_step(act), "", 0, timed_out=False)

    [record] = _acts(repo)
    assert "tok-SECRET-9" not in json.dumps(record)
    stored = (repo / "docs/specs/story-1" / record["got_file"]).read_text(encoding="utf-8")
    assert "tok-SECRET-9" not in stored
    assert stored.count("line ") == 400


def test_a_long_output_is_kept_whole_in_a_file_and_cut_short_on_the_ledger(repo: Path) -> None:
    driver = _driver(repo)
    long_output = "\n".join(f"row {n}" for n in range(1000))
    act: dict[str, Any] = {"type": "act", "act": "command", "summary": "tool list → exit 0", "got": long_output}

    _ = driver._grade("s-1", [], _in_step(act), "", 0, timed_out=False)

    [record] = _acts(repo)
    assert record["got_file"].startswith("qa/steps/s-1-act-1-got")
    assert (repo / "docs/specs/story-1" / record["got_file"]).read_text(encoding="utf-8") == long_output
    assert len(record["got"]) < len(long_output)
    assert record["got"].startswith("row 0\nrow 1\n")


class _Links(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        _ = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        body = b'{"id": "lnk-42", "idToken": "tok-abc"}' if self.path == "/v1/session" else b'{"id": "lnk-42"}'
        self.send_response(201)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        _ = self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


@pytest.fixture
def links() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Links)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def _qa(tmp_path: Path, emitted: list[dict[str, Any]], base_url: str = "http://127.0.0.1:1", caller: Any = None) -> Any:
    recorder = harness._Recorder(fd=-1)
    recorder.emit = emitted.append
    return harness.Qa(
        scenario_id="s-1",
        target=harness.Target("api", base_url=base_url),
        root=tmp_path,
        spec_dir=tmp_path,
        qa_dir=tmp_path / "qa",
        covers=["ac:1"],
        recorder=recorder,
        grpc_caller=caller,
    )


def _emitted_acts(emitted: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [record for record in emitted if record["type"] == "act"]


def test_a_request_records_its_method_address_body_status_and_response(tmp_path: Path, links: str) -> None:
    emitted: list[dict[str, Any]] = []
    qa = _qa(tmp_path, emitted, links)

    _ = qa.http.post("/v1/links", json_body={"name": "acme"}, headers={"Authorization": "Bearer abc"}, expect_status=201)

    [act] = _emitted_acts(emitted)
    assert act["act"] == "http"
    assert act["summary"] == f"POST {links}/v1/links → 201"
    assert '{"name": "acme"}' in act["sent"]
    assert "Bearer abc" not in act["sent"]
    assert "Authorization: [REDACTED 10 chars]" in act["sent"]
    assert act["got"] == '{"id": "lnk-42"}'
    assert isinstance(act["at_ms"], int)


def test_a_password_sent_and_a_token_answered_in_a_body_stay_out_of_the_trail(tmp_path: Path, links: str) -> None:
    emitted: list[dict[str, Any]] = []
    qa = _qa(tmp_path, emitted, links)

    _ = qa.http.post("/v1/session", json_body={"email": "hank@example.com", "password": "hunter2", "keep": True}, expect_status=201)

    [act] = _emitted_acts(emitted)
    assert act["sent"].endswith('{"email": "hank@example.com", "password": "[REDACTED 7 chars]", "keep": true}')
    assert act["got"] == '{"id": "lnk-42", "idToken": "[REDACTED 7 chars]"}'


def test_a_request_that_could_not_connect_still_records_what_it_asked(tmp_path: Path) -> None:
    emitted: list[dict[str, Any]] = []
    qa = _qa(tmp_path, emitted)

    with pytest.raises(Exception, match="could not connect"):
        _ = qa.http.get("/v1/links")

    [act] = _emitted_acts(emitted)
    assert act["summary"] == "GET http://127.0.0.1:1/v1/links → no answer"


def test_a_command_records_its_arguments_exit_code_and_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    emitted: list[dict[str, Any]] = []
    qa = _qa(tmp_path, emitted)
    tools = load_harness_module("ostler_qa_tools")
    tool = tools.Tool(qa, "python", sys.executable)

    result = tool.run("-c", "import sys; print('made 3 rows'); print('one warning', file=sys.stderr); sys.exit(2)")

    assert result.exit_code == 2
    [act] = _emitted_acts(emitted)
    assert act["act"] == "command"
    assert act["summary"].startswith(f"{sys.executable} -c ")
    assert act["summary"].endswith("→ exit 2")
    assert "made 3 rows" in act["got"]
    assert "one warning" in act["got"]


def test_a_grpc_call_records_its_method_request_status_and_reply(tmp_path: Path) -> None:
    emitted: list[dict[str, Any]] = []
    method = "ticket.v1.TicketService/GetTicket"
    reply = grpc.Reply(status="OK", message="", messages=({"ticket": {"id": "T-1"}},))
    caller = grpc.RecordedCaller({grpc.RecordedCaller.key(method, {"id": "T-1"}): reply})
    qa = _qa(tmp_path, emitted, "grpc://localhost:50051", caller)

    _ = qa.grpc.call(method, {"id": "T-1"})

    [act] = _emitted_acts(emitted)
    assert act["act"] == "grpc"
    assert act["summary"] == f"{method} on localhost:50051 → OK"
    assert '"id": "T-1"' in act["sent"]
    assert '"ticket"' in act["got"]


def _report_spec(tmp_path: Path, log: list[dict[str, Any]]) -> Path:
    spec = tmp_path / "docs/specs/story-1"
    (spec / "qa").mkdir(parents=True, exist_ok=True)
    (spec / "qa/qa-run.ndjson").write_text("".join(json.dumps(record) + "\n" for record in log), encoding="utf-8")
    (spec / "qa/run-manifest.json").write_text(json.dumps({"runId": "qa-run-1", "artifacts": []}), encoding="utf-8")
    return spec


def test_the_report_lists_each_act_under_its_step_before_the_check_that_followed_it(tmp_path: Path) -> None:
    log: list[dict[str, Any]] = [
        {"kind": "session_start", "run_id": "qa-run-1", "story": "story-1", "ts": "2026-08-22T10:00:00Z"},
        {"kind": "scenario_start", "scenario": "s", "target": "api", "driver": "python", "mechanism": "live", "covers": ["ac:1"]},
        {
            "kind": "act", "scenario": "s", "act": "http", "summary": "POST http://127.0.0.1:8099/v1/links → 201",
            "sent": '{"name": "acme"}', "got": '{"id": "lnk-42"}', "got_file": "qa/steps/s-act-1-got.txt",
            "step": STEP[0], "step_label": STEP[1],
        },
        {
            "kind": "assert", "id": "s-1", "label": "the link is created", "check": "scenario_check",
            "params": {"actual": 201, "expected": 201}, "result": "PASS", "covers": ["ac:1"], "scenario": "s",
            "action": 1, "step": STEP[0], "step_label": STEP[1],
        },
        {"kind": "act", "scenario": "s", "act": "command", "summary": "tool list → exit 0", "got": "row 1\nrow 2", "step": STEP[0], "step_label": STEP[1]},
        {"kind": "step", "id": STEP[0], "label": STEP[1], "cmd": "", "exit_code": 0, "driver": "python", "scenario": "s"},
        {"kind": "scenario_stop", "scenario": "s", "status": "passed", "assertions": 1, "failures": 0},
        {"kind": "session_stop", "run_id": "qa-run-1", "status": "passed", "ts": "2026-08-22T10:01:00Z"},
    ]
    spec = _report_spec(tmp_path, log)

    data = build_report(spec)
    step = data["scenarios"][0]["steps"][0]
    assert [view["summary"] for view in step["acts"]] == ["POST http://127.0.0.1:8099/v1/links → 201", "tool list → exit 0"]

    steps = render_report(data).split("## Scenarios, step by step", 1)[1]
    request = steps.index("`POST http://127.0.0.1:8099/v1/links → 201`")
    check = steps.index("✓ the link is created")
    command = steps.index("`tool list → exit 0`")
    assert request < check < command
    assert 'sent `{"name": "acme"}`' in steps
    assert 'got `{"id": "lnk-42"}`' in steps
    assert "[whole output](qa/steps/s-act-1-got.txt)" in steps
    assert "row 1\n" in steps
    assert "row 2\n" in steps
