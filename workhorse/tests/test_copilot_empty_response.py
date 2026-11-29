"""Copilot CLI empty-model-response recovery: transient classification, early session capture, single-count usage, and runner retry."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from _fakes import FakeClock
from workhorse import otel
from workhorse.config_run import AgentResilience, RunConfig
from workhorse.runner.backends.copilot import CopilotBackend, CopilotTranscript
from workhorse.runner.backends.jsonl import stream_jsonl
from workhorse.runner.failure import BackendInvocationError
from workhorse.runner.ladder import AgentRunner

SESSION = "dcc280e6-b098-4e69-8e79-7520e70aa6e1"
EMPTY_ERROR_LINE = "Error: The model returned an empty response, so the run produced no answer."


def _usage_record(input_tokens: int, output_tokens: int) -> dict:
    return {
        "type": "session.usage_record",
        "data": {
            "usage": {
                "inputTokens": input_tokens,
                "outputTokens": output_tokens,
                "cacheReadTokens": 0,
                "cacheWriteTokens": 0,
                "reasoningTokens": 0,
            }
        },
    }


def _write_events(home: Path, session_id: str, events: list[dict]) -> None:
    target = home / "session-state" / session_id / "events.jsonl"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")


def _scripted_stream(lines: list[str], returncode: int):
    """Run the real ``stream_jsonl`` parser over scripted stdout lines without spawning a child process."""

    def fake_subprocess(cmd, node_id, timeout, on_line, **_kwargs):
        for raw in lines:
            if on_line(raw + "\n"):
                return False, returncode
        return False, returncode

    def run(cmd, node_id, timeout, stdin_data, on_event, **options):
        with patch("workhorse.runner.process.stream_subprocess", fake_subprocess):
            return stream_jsonl(cmd, node_id, timeout, stdin_data, on_event, **options)

    return run


def _run_turn(backend: CopilotBackend, tmp_path: Path, session_id_path: Path | None = None) -> str:
    return backend.run_turn(
        "Judge every criterion.",
        "qa-review",
        session_id_path,
        timeout=60.0,
        resilience=AgentResilience(),
        cwd=str(tmp_path),
    )


def test_copilot_empty_response_exit_is_transient_persists_session_and_records_usage_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When Copilot prints the empty-response error before ``result`` and exits 1, the turn is transient, keeps its session id from ``session.start``, and records session usage once."""
    home = tmp_path / "copilot-home"
    monkeypatch.setenv("COPILOT_HOME", str(home))
    _write_events(home, SESSION, [_usage_record(120, 15)])
    lines = [
        json.dumps({"type": "session.start", "data": {"sessionId": SESSION}}),
        json.dumps(
            {
                "type": "assistant.message",
                "data": {
                    "content": "Inspecting recorded evidence first.",
                    "toolRequests": [{"toolCallId": "c1", "toolName": "view", "arguments": {"path": "/tmp/a"}}],
                },
            }
        ),
        json.dumps({"type": "assistant.message", "data": {"content": "", "toolRequests": []}}),
        EMPTY_ERROR_LINE,
        json.dumps({"type": "result", "sessionId": SESSION, "exitCode": 1}),
    ]
    sid_path = tmp_path / "sessions" / "qa-review.sid"
    recorded_usages = []
    monkeypatch.setattr(otel, "turn_result", recorded_usages.append)

    backend = CopilotBackend(_scripted_stream(lines, returncode=1))
    with pytest.raises(BackendInvocationError) as exc_info:
        _run_turn(backend, tmp_path, sid_path)

    assert exc_info.value.transient is True
    assert exc_info.value.timed_out is False
    assert sid_path.read_text(encoding="utf-8").strip() == SESSION
    assert len(recorded_usages) == 1
    assert recorded_usages[0].output_tokens == 15


def test_copilot_normal_turn_merges_session_usage_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A turn that reaches ``result`` merges session usage exactly once without double counting in the post-stream fallback."""
    home = tmp_path / "copilot-home"
    monkeypatch.setenv("COPILOT_HOME", str(home))
    _write_events(home, SESSION, [_usage_record(100, 25)])
    lines = [
        json.dumps({"type": "session.start", "data": {"sessionId": SESSION}}),
        json.dumps({"type": "assistant.message", "data": {"content": "All green.", "toolRequests": []}}),
        json.dumps({"type": "result", "sessionId": SESSION, "exitCode": 0}),
    ]
    recorded_usages = []
    monkeypatch.setattr(otel, "turn_result", recorded_usages.append)

    answer = _run_turn(CopilotBackend(_scripted_stream(lines, returncode=0)), tmp_path)

    assert answer == "All green."
    assert len(recorded_usages) == 1
    assert recorded_usages[0].output_tokens == 25


def test_empty_terminal_assistant_message_clears_earlier_tool_preamble(tmp_path: Path) -> None:
    """An earlier tool-call preamble never masquerades as the final answer when the terminal non-tool message is empty."""
    lines = [
        json.dumps({"type": "session.start", "data": {"sessionId": SESSION}}),
        json.dumps(
            {
                "type": "assistant.message",
                "data": {
                    "content": "Reading files before answering.",
                    "toolRequests": [{"toolCallId": "c1", "toolName": "view", "arguments": {"path": "/tmp/a"}}],
                },
            }
        ),
        json.dumps({"type": "assistant.message", "data": {"content": "", "toolRequests": []}}),
        json.dumps({"type": "result", "sessionId": SESSION, "exitCode": 0}),
    ]
    backend = CopilotBackend(_scripted_stream(lines, returncode=0))
    with pytest.raises(BackendInvocationError) as exc_info:
        _run_turn(backend, tmp_path)

    assert exc_info.value.transient is True
    assert "No result text" in str(exc_info.value)


def test_copilot_transcript_captures_session_id_from_session_start() -> None:
    """The transcript mapper knows the session id as soon as ``session.start`` arrives."""
    mapper = CopilotTranscript()
    assert mapper.updates({"type": "session.start", "data": {"sessionId": SESSION}}) == []
    assert mapper.session_id == SESSION


def test_agent_runner_retries_copilot_empty_response_and_resumes_same_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """End-to-end: ``AgentRunner.turn`` retries a Copilot empty-response exit on the recorded session and returns the retry's structured result."""
    home = tmp_path / "copilot-home"
    monkeypatch.setenv("COPILOT_HOME", str(home))
    seen_cmds: list[list[str]] = []
    attempts = [
        (
            [
                json.dumps({"type": "session.start", "data": {"sessionId": SESSION}}),
                json.dumps({"type": "assistant.message", "data": {"content": "", "toolRequests": []}}),
                EMPTY_ERROR_LINE,
                json.dumps({"type": "result", "sessionId": SESSION, "exitCode": 1}),
            ],
            1,
        ),
        (
            [
                json.dumps({"type": "session.resume", "data": {"sessionId": SESSION}}),
                json.dumps(
                    {
                        "type": "assistant.message",
                        "data": {"content": json.dumps({"verdict": "passed"}), "toolRequests": []},
                    }
                ),
                json.dumps({"type": "result", "sessionId": SESSION, "exitCode": 0}),
            ],
            0,
        ),
    ]

    def fake_subprocess(cmd, node_id, timeout, on_line, **_kwargs):
        seen_cmds.append(list(cmd))
        lines, rc = attempts.pop(0)
        for raw in lines:
            if on_line(raw + "\n"):
                return False, rc
        return False, rc

    def stream(cmd, node_id, timeout, stdin_data, on_event, **options):
        with patch("workhorse.runner.process.stream_subprocess", fake_subprocess):
            return stream_jsonl(cmd, node_id, timeout, stdin_data, on_event, **options)

    cfg = RunConfig(
        backend=CopilotBackend(stream),
        resilience=AgentResilience(max_invoke_retries=2, invoke_backoff_base_s=0.0),
    )
    runner = AgentRunner.from_config(cfg, clock=FakeClock())
    sid_path = tmp_path / "runs" / "r1" / "sessions" / "qa-review.sid"

    out = runner.turn(
        "Judge every criterion.",
        "qa-review",
        sid_path,
        timeout=60.0,
        cwd=str(tmp_path),
    )

    assert json.loads(out) == {"verdict": "passed"}
    assert len(seen_cmds) == 2
    assert "--session-id" not in seen_cmds[0]
    idx = seen_cmds[1].index("--session-id")
    assert seen_cmds[1][idx + 1] == SESSION
