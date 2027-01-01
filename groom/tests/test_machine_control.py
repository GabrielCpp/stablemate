"""Tests for remote Control forwarding over groom's machine link, HTTP routes, gates, and CLI."""

from __future__ import annotations

import asyncio
import io
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import pytest
from litestar.testing import TestClient
from workhorse import control

from groom import (
    cli,
    dispatch_ledger,
    machine_dispatch,
    machine_link,
    machine_mirror,
    machines,
    machines_cli,
    state,
    store,
)
from groom.app import create_app
from groom.dispatch_refusals import ControlFailed, MachineOffline
from groom.machine_frames import FROM_GROOM, FROM_WORKER, Control, Reply
from groom.machine_spool import HeldRun, RunRecord
from groom.machine_worker import Worker, _Session
from groom.models import GateInfo, WorkflowContainer, WorkflowState
from groom.routes.gates import _answer


class _FakeSocket:
    def __init__(self) -> None:
        self.sent: list[str] = []

    async def send(self, message: str) -> None:
        self.sent.append(message)


@pytest.fixture
def isolated_groom(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv("GROOM_DB", str(tmp_path / "groom.db"))
    monkeypatch.setenv("STABLEMATE_CONFIG", str(tmp_path / "config.toml"))
    store.reset()
    for bucket in (state.WORKFLOWS, state.RUNS, state.LOG, state._gate_locks):
        bucket.clear()
    yield tmp_path
    for bucket in (state.WORKFLOWS, state.RUNS, state.LOG, state._gate_locks):
        bucket.clear()
    store.reset()


def _make_worker_with_run(tmp_path: Path, run_id: str) -> tuple[Worker, HeldRun]:
    launch_dir = tmp_path / "launch"
    launch_dir.mkdir(exist_ok=True)
    worker = Worker("bench", "ws://127.0.0.1:1", "tok", tmp_path / "spool")
    record = RunRecord(run_id=run_id, workflow="coder", launch_dir=str(launch_dir), attempt=1.0)
    held = HeldRun(folder=tmp_path / "spool" / "runs" / run_id, record=record)
    held.run_dir.mkdir(parents=True, exist_ok=True)
    worker._spool.held[run_id] = held
    return worker, held


def test_control_and_reply_frame_round_trip() -> None:
    frame = Control(
        id=7,
        run_id="coder-1",
        request={"action": "reload", "at_boundary": True, "params": {"pause": True}},
    )
    decoded = FROM_GROOM.validate_json(frame.model_dump_json())
    assert isinstance(decoded, Control)
    assert (decoded.id, decoded.run_id) == (7, "coder-1")
    assert decoded.request == {"action": "reload", "at_boundary": True, "params": {"pause": True}}

    reply = FROM_WORKER.validate_json(Reply(id=7, ok=True, payload={"ok": True, "cut": False}).model_dump_json())
    assert isinstance(reply, Reply) and reply.payload == {"ok": True, "cut": False}

    empty = FROM_WORKER.validate_json(Reply(id=8, ok=False, error="gone").model_dump_json())
    assert isinstance(empty, Reply) and empty.payload == {}


def test_worker_obey_control_dispatches_to_control_channel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    worker, held = _make_worker_with_run(tmp_path, "r1")
    channel = control.ControlChannel()
    control.arm(channel)
    control.report_with(lambda: {"state": "pick", "flow": "Coder"})
    answered: list[control.Request] = []
    sent_dirs: list[Path] = []

    def fake_send(run_dir: Path, req: control.Request) -> dict[str, object]:
        sent_dirs.append(Path(run_dir))
        return channel.arrive(req)

    monkeypatch.setattr(control, "send", fake_send)

    async def scenario() -> list[Reply]:
        sock = _FakeSocket()
        session = _Session(worker, cast(Any, sock))
        def answer_gate(req: control.Request) -> dict[str, object]:
            answered.append(req)
            return {"ok": True, "path": req.path}
        async with asyncio.TaskGroup() as group:
            await session._obey(group, Control(id=1, run_id="r1", request={"action": "status"}))
            await session._obey(
                group,
                Control(
                    id=2,
                    run_id="r1",
                    request={"action": "reload", "at_boundary": True, "params": {"pause": True}},
                ),
            )
            with channel.answering(answer_gate):
                await session._obey(
                    group,
                    Control(
                        id=3,
                        run_id="r1",
                        request={"action": "answer", "path": "/remote/gate.md", "body": "yes"},
                    ),
                )
        return [cast(Reply, FROM_WORKER.validate_json(raw)) for raw in sock.sent]

    try:
        replies = asyncio.run(scenario())
    finally:
        control.arm(None)
        worker.close()

    assert sent_dirs == [held.run_dir, held.run_dir, held.run_dir]
    assert replies[0].ok and replies[0].payload == {"state": "pick", "flow": "Coder"}
    assert replies[1].ok and replies[1].payload == {"ok": True, "cut": False}
    assert any(r.action == control.RELOAD and r.at_boundary and r.params == {"pause": True} for r in channel.held)
    assert replies[2].ok and replies[2].payload == {"ok": True, "path": "/remote/gate.md"}
    assert len(answered) == 1 and answered[0].body == "yes"


def test_worker_obey_control_handles_missing_run_bad_request_and_socket_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    worker, _held = _make_worker_with_run(tmp_path, "r1")

    def boom(_run_dir: Path, _req: control.Request) -> dict[str, object]:
        raise control.Unanswered("timed out waiting for run")

    monkeypatch.setattr(control, "send", boom)

    async def scenario() -> list[Reply]:
        sock = _FakeSocket()
        session = _Session(worker, cast(Any, sock))
        async with asyncio.TaskGroup() as group:
            await session._obey(group, Control(id=1, run_id="missing", request={"action": "status"}))
            await session._obey(group, Control(id=2, run_id="r1", request={}))
            await session._obey(group, Control(id=3, run_id="r1", request={"action": "status"}))
        return [cast(Reply, FROM_WORKER.validate_json(raw)) for raw in sock.sent]

    try:
        replies = asyncio.run(scenario())
    finally:
        worker.close()

    assert (replies[0].ok, replies[0].error) == (False, "no such run: missing")
    assert not replies[1].ok and "action" in replies[1].error
    assert not replies[2].ok and "timed out" in replies[2].error


def test_machine_dispatch_control_success_and_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[tuple[str, Control]] = []

    def fake_ask(machine: str, cmd: Control) -> Reply:
        captured.append((machine, cmd))
        if cmd.run_id == "offline":
            raise MachineOffline(machine)
        if cmd.run_id == "missing":
            return Reply(id=1, ok=False, error="no such run: missing")
        return Reply(id=1, ok=True, payload={"state": "pick"})

    monkeypatch.setattr(machine_link, "ask", fake_ask)

    assert machine_dispatch.control("bench", "r1", {"action": "status"}) == {"state": "pick"}
    assert captured[0][0] == "bench" and isinstance(captured[0][1], Control)
    assert captured[0][1].request == {"action": "status"}

    with pytest.raises(ControlFailed, match="no such run: missing"):
        machine_dispatch.control("bench", "missing", {"action": "status"})
    with pytest.raises(MachineOffline, match="bench"):
        machine_dispatch.control("bench", "offline", {"action": "status"})


def test_remote_gate_answer_forwards_questions_and_answer(
    isolated_groom: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mirror = machine_mirror.mirror_dir("bench", "coder", "r1")
    mirror.mkdir(parents=True)
    wf = WorkflowContainer(
        container_id="r1", run_id="r1", name="coder", native=True, runs_volume=str(mirror), state=WorkflowState.BLOCKED
    )
    wf.gates["docs/gate.md"] = GateInfo(workflow_id="r1", file_path="docs/gate.md", question="approve?")
    state.WORKFLOWS["r1"] = wf

    calls: list[tuple[str, str, dict[str, Any]]] = []

    def fake_control(machine: str, run_id: str, req: dict[str, Any]) -> dict[str, Any]:
        calls.append((machine, run_id, req))
        if req["action"] == control.QUESTIONS:
            return {
                "ok": True,
                "questions": [{"path": "/remote/repo/docs/gate.md", "kind": "operator", "question": "approve?"}],
            }
        return {"ok": True, "path": req["path"]}

    monkeypatch.setattr(machine_dispatch, "control", fake_control)
    result = asyncio.run(_answer(wf, "r1", "docs/gate.md", "ship it"))

    assert result.ok and "bench" in result.message
    assert wf.state == WorkflowState.RUNNING and "docs/gate.md" not in wf.gates
    assert calls == [
        ("bench", "r1", {"action": "questions"}),
        ("bench", "r1", {"action": "answer", "path": "/remote/repo/docs/gate.md", "body": "ship it"}),
    ]
    assert state.LOG[-1]["via"] == "machine"


def test_remote_gate_answer_reports_offline_and_machine_waits(
    isolated_groom: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mirror = machine_mirror.mirror_dir("bench", "coder", "r2")
    mirror.mkdir(parents=True)
    wf = WorkflowContainer(
        container_id="r2", run_id="r2", name="coder", native=True, runs_volume=str(mirror), state=WorkflowState.BLOCKED
    )
    state.WORKFLOWS["r2"] = wf

    monkeypatch.setattr(machine_dispatch, "control", lambda m, _r, _q: (_ for _ in ()).throw(MachineOffline(m)))
    offline = asyncio.run(_answer(wf, "r2", "docs/gate.md", "go"))
    assert not offline.ok and "not connected" in offline.message

    monkeypatch.setattr(
        machine_dispatch,
        "control",
        lambda _m, _r, _q: {"ok": True, "questions": [{"path": "/remote/gate.md", "kind": "machine", "question": "w"}]},
    )
    machine_wait = asyncio.run(_answer(wf, "r2", "gate.md", "go"))
    assert not machine_wait.ok and "producer" in machine_wait.message


def test_http_control_endpoints(isolated_groom: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    machines.add("bench")
    seen: list[tuple[str, str, dict[str, Any]]] = []

    def fake_control(machine: str, run_id: str, req: dict[str, Any]) -> dict[str, Any]:
        seen.append((machine, run_id, req))
        if run_id == "offline":
            raise MachineOffline(machine)
        if run_id == "missing":
            raise ControlFailed("no such run: missing")
        if run_id == "broken":
            raise ControlFailed("no run is listening on control.sock")
        return {"ok": True, "cut": False}

    monkeypatch.setattr(machine_dispatch, "control", fake_control)
    mirror = machine_mirror.mirror_dir("bench", "coder", "r-remote")
    mirror.mkdir(parents=True)
    state.WORKFLOWS["r-remote"] = WorkflowContainer(
        container_id="r-remote", run_id="r-remote", name="coder", native=True, runs_volume=str(mirror)
    )
    dispatch_ledger.dispatch_enqueue("r-ledger", queue="coder", command="workhorse-coder", launch_dir="/job", machine="bench")

    with TestClient(create_app()) as client:
        ok = client.post(
            "/api/machines/bench/control",
            json={"run_id": "r1", "request": {"action": "reload", "at_boundary": True, "params": {"pause": True}}},
        )
        assert ok.status_code == 200 and ok.json() == {"ok": True, "reply": {"ok": True, "cut": False}}
        assert client.post("/api/machines/ghost/control", json={"run_id": "r1", "request": {"action": "status"}}).status_code == 404
        assert client.post("/api/machines/bench/control", json={"request": {"action": "status"}}).status_code == 422
        assert client.post("/api/machines/bench/control", json={"run_id": "r1", "request": {}}).status_code == 422
        assert client.post("/api/machines/bench/control", json={"run_id": "offline", "request": {"action": "status"}}).status_code == 409
        assert client.post("/api/machines/bench/control", json={"run_id": "missing", "request": {"action": "status"}}).status_code == 404
        assert client.post("/api/machines/bench/control", json={"run_id": "broken", "request": {"action": "status"}}).status_code == 502

        assert client.post("/api/run/r-remote/control", json={"action": "status"}).status_code == 200
        assert client.post("/api/run/r-ledger/control", json={"request": {"action": "questions"}}).status_code == 200
        assert client.post("/api/run/unknown-run/control", json={"action": "status"}).status_code == 404

    assert ("bench", "r-remote", {"action": "status"}) in seen
    assert ("bench", "r-ledger", {"action": "questions"}) in seen


def test_cli_machines_control_parses_and_dispatches(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sent: list[tuple[str, str, dict[str, Any] | None]] = []

    def fake_request(method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
        sent.append((method, path, body))
        action = (body or {}).get("request", {}).get("action")
        if action == "status":
            return 200, {"ok": True, "reply": {"state": "pick", "flow": "Coder"}}
        if action == "questions":
            return 200, {"ok": True, "reply": {"ok": True, "questions": [{"path": "g.md", "kind": "operator", "question": "ok?"}]}}
        if action == "answer":
            return 200, {"ok": True, "reply": {"ok": True, "path": "docs/gate.md"}}
        return 200, {"ok": True, "reply": {"ok": True, "cut": False}}

    monkeypatch.setattr(machines_cli, "request", fake_request)

    cli.main(["machines", "control", "bench", "r1", "reload", "--at-boundary", "--param", "pause=true", "--param", "turns=3", "--param", "note=hi"])
    assert sent[-1] == (
        "POST",
        "machines/bench/control",
        {"run_id": "r1", "request": {"action": "reload", "core": False, "at_boundary": True, "params": {"pause": True, "turns": 3, "note": "hi"}}},
    )

    capsys.readouterr()
    cli.main(["machines", "control", "bench", "r1", "status", "--json"])
    assert json.loads(capsys.readouterr().out) == {"state": "pick", "flow": "Coder"}

    cli.main(["machines", "control", "bench", "r1", "questions"])
    assert "g.md" in capsys.readouterr().out

    cli.main(["machines", "control", "bench", "r1", "answer", "--gate", "docs/gate.md", "--text", "yes"])
    assert sent[-1][2] == {"run_id": "r1", "request": {"action": "answer", "path": "docs/gate.md", "body": "yes"}}

    monkeypatch.setattr("sys.stdin", io.StringIO("from stdin\n"))
    cli.main(["machines", "control", "bench", "r1", "answer"])
    assert sent[-1][2] == {"run_id": "r1", "request": {"action": "answer", "path": "", "body": "from stdin\n"}}

    cli.main(["machines", "control", "bench", "r1", "switch-profile", "cheap"])
    assert sent[-1][2] == {"run_id": "r1", "request": {"action": "switch-profile", "profile": "cheap"}}

    cli.main(["machines", "control", "bench", "r1", "switch-cli", "claude", "--at-boundary"])
    assert sent[-1][2] == {"run_id": "r1", "request": {"action": "reload", "core": True, "at_boundary": True, "cli": "claude"}}


def test_cli_machines_control_rejects_misplaced_flags_and_errors(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for bad in (
        ["machines", "control", "bench", "r1", "switch-profile"],
        ["machines", "control", "bench", "r1", "status", "--param", "a=1"],
        ["machines", "control", "bench", "r1", "reload", "--param", "badspec"],
        ["machines", "control", "bench", "r1", "status", "stray"],
    ):
        with pytest.raises(SystemExit) as exc:
            cli.main(bad)
        assert exc.value.code == 1

    monkeypatch.setattr(
        machines_cli, "request", lambda *_args: (200, {"ok": True, "reply": {"ok": False, "error": "not blocked"}})
    )
    with pytest.raises(SystemExit) as exc:
        cli.main(["machines", "control", "bench", "r1", "answer", "--text", "ok"])
    assert exc.value.code == 1
    assert "not blocked" in capsys.readouterr().err
