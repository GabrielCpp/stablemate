"""Tests for groom.projection — the one dataclass→JSON layer."""
from __future__ import annotations

import json
import time

from groom import projection, state
from groom.status import DEAD_AFTER_S
from groom.models import GateInfo, RunTelemetry, WorkflowContainer, WorkflowState


def _wf(container_id="abc123", **kwargs) -> WorkflowContainer:
    return WorkflowContainer(container_id=container_id, name=kwargs.pop("name", "demo"), **kwargs)


def _tel(run_id="abc123", **kwargs) -> RunTelemetry:
    return RunTelemetry(run_id=run_id, **kwargs)


def _blocked(container_id="abc123", file_path="docs/a.md", question="Which one?", **kwargs):
    """A run with a hot-cache wait-kind=operator and a gate_path + question — the telemetry state that drives the row's BLOCKED state under the new model."""
    wf = _wf(container_id, **kwargs)
    tel = RunTelemetry(
        run_id=kwargs.get("run_id", container_id),
        activity=kwargs.get("activity", ""),
        wait_kind="operator",
        wait_gate_path=file_path,
        wait_gate_question=question,
        last_telemetry_ts=kwargs.get("last_telemetry_ts", 1_700_000_000.0),
        first_seen_ts=time.time(),
        last_beat_ts=time.time(),
    )
    wf.gates[file_path] = GateInfo(workflow_id=container_id, file_path=file_path, question=question)
    wf.state = WorkflowState.BLOCKED
    return wf, tel


class _runs_are:
    """Swap the telemetry hot cache for the duration of a test."""

    def __init__(self, mapping):
        self.mapping = mapping

    def __enter__(self):
        self.prev = dict(state.RUNS)
        state.RUNS.clear()
        state.RUNS.update(self.mapping)

    def __exit__(self, *exc):
        state.RUNS.clear()
        state.RUNS.update(self.prev)


class _scanning:
    def __init__(self, value):
        self.value = value

    def __enter__(self):
        self.prev = state.SCANNING
        state.SCANNING = self.value

    def __exit__(self, *exc):
        state.SCANNING = self.prev


def test_wait_kind_alone_reports_blocked_with_no_gate_path():
    wf = _wf("r")
    tel = _tel("r", wait_kind="operator", first_seen_ts=time.time())
    assert projection.row_state_of(wf, tel, time.time(), "operator") == "blocked"
    gates = projection.reported_gates(wf, tel)
    assert len(gates) == 1
    assert gates[0].file_path == ""
    assert gates[0].question == ""
    assert gates[0].kind == "operator"


def test_fleet_rows_include_every_instance():
    blk_wf, blk_tel = _blocked("blk", question="CI is red — pick an option")
    with _runs_are({
        blk_tel.run_id: blk_tel,
        "run": _tel("run", current_node="write_epic"),
        "fin": _tel("fin"),
    }):
        rows = projection.fleet_rows([
            _wf("run", state=WorkflowState.RUNNING, current_node="write_epic"),
            blk_wf,
            _wf("fin", state=WorkflowState.FINISHED, exit_code=0),
        ])
    assert {r["id"] for r in rows} == {"run", "blk", "fin"}
    blk = next(r for r in rows if r["id"] == "blk")
    assert blk["question"] == ""
    assert blk["gate_path"] == "docs/a.md"
    assert blk["gate_count"] == 1
    assert blk["state"] == "blocked"


def test_fleet_rows_order_blocked_then_live_then_dead_then_finished():
    now = 1_700_000_000.0
    blk_wf, blk_tel = _blocked("blk", name="a", file_path="docs/a.md")
    with _runs_are({
        "live": _tel("live", last_beat_ts=now - 5),
        "dead": _tel("dead", last_beat_ts=now - DEAD_AFTER_S - 600),
        blk_tel.run_id: blk_tel,
    }):
        rows = projection.fleet_rows(
            [
                _wf("fin", name="d", state=WorkflowState.FINISHED, exit_code=0, run_id="fin"),
                _wf("dead", name="c", state=WorkflowState.RUNNING, run_id="dead"),
                _wf("live", name="b", state=WorkflowState.RUNNING, run_id="live"),
                blk_wf,
            ],
            now=now,
        )
    assert [r["id"] for r in rows] == ["blk", "live", "dead", "fin"]
    by_id = {r["id"]: r for r in rows}
    assert by_id["live"]["status"] == "alive" and by_id["live"]["status_label"] == "running"
    assert by_id["dead"]["status"] == "dead" and by_id["dead"]["status_label"] == "dead"
    assert by_id["fin"]["status"] == "done"


def test_a_row_without_telemetry_reads_its_status_from_the_container():
    with _runs_are({}):
        [row] = projection.fleet_rows([_wf("x", state=WorkflowState.RUNNING)])
    assert row["status"] == "alive" and row["status_label"] == "running"


def test_finished_row_carries_its_exit_hint():
    with _runs_are({}):
        rows = projection.fleet_rows([
            _wf("a", state=WorkflowState.FINISHED, exit_code=1),
            _wf("b", state=WorkflowState.RUNNING, exit_code=0),
        ])
    by_id = {r["id"]: r for r in rows}
    assert by_id["a"]["exit_hint"] == "exited 1"
    assert by_id["b"]["exit_hint"] == ""


def test_telemetry_outranks_the_containers_exit_state():
    now = 5_000.0
    wf = _wf("x", state=WorkflowState.FINISHED, exit_code=0)
    tel = _tel("x", last_beat_ts=now - 1, first_seen_ts=now - 100)
    with _runs_are({"x": tel}):
        [row] = projection.fleet_rows([wf], now=now)
    assert row["status"] == "alive" and row["status_label"] == "running"


def test_query_filters_the_fleet():
    wfs = [
        _wf("a", name="coder-001", workflow_type="coder", state=WorkflowState.RUNNING),
        _wf("b", name="author-002", workflow_type="author", state=WorkflowState.IDLE),
    ]
    with _runs_are({}):
        assert [r["id"] for r in projection.fleet_rows(wfs, query="author")] == ["b"]
        assert [r["id"] for r in projection.fleet_rows(wfs, query="nomatch")] == []


def test_status_bar_counts_states():
    blk_wf, blk_tel = _blocked("a")
    with _runs_are({blk_tel.run_id: blk_tel}):
        status = projection.status_bar([
            blk_wf,
            _wf("b", state=WorkflowState.RUNNING),
            _wf("c", state=WorkflowState.RUNNING),
            _wf("d", state=WorkflowState.IDLE),
        ])
    assert status["counts"]["blocked"] == 1
    assert status["counts"]["running"] == 2
    assert status["counts"]["idle"] == 1
    assert status["counts"]["finished"] == 0
    assert status["workers"] == 4


def test_state_message_reports_whether_discovery_is_still_running():
    with _scanning(True):
        assert projection.state_message([])["scanning"] is True
    with _scanning(False):
        assert projection.state_message([])["scanning"] is False


def test_state_message_is_json_serializable():
    now = 1_700_000_000.0
    blk_wf, blk_tel = _blocked("blk")
    with _runs_are({
        "run": _tel("run", last_beat_ts=now - 5),
        blk_tel.run_id: blk_tel,
    }):
        msg = projection.state_message(
            [blk_wf, _wf("run", state=WorkflowState.RUNNING, run_id="run")],
            now=now,
        )
    assert json.loads(json.dumps(msg)) == msg
    assert msg["type"] == "state"
    assert {"runs", "status", "scanning", "ts"} <= set(msg)


def test_run_message_row_matches_the_same_row_in_the_state_message():
    now = 1_700_000_000.0
    wf, tel = _blocked("blk", name="a")
    with _runs_are({tel.run_id: tel}):
        full = projection.state_message([wf], now=now)
        one = projection.run_message(wf, now=now)
    assert one["type"] == "run"
    assert one["run"] == full["runs"][0]


def test_run_detail_carries_gates_head_metrics_and_logs():
    now = 1_700_000_000.0
    wf, tel = _blocked(file_path="docs/gate.md", activity="reviewing ACME-4")
    detail = projection.run_detail(
        wf,
        tel,
        {"span_count": 12, "error_count": 0},
        [{"ts": now, "severity": "INFO", "node": "review", "body": "hello"}],
        now=now,
    )
    assert detail["found"] is True and detail["id"] == "abc123"
    assert {"head", "gates", "metrics", "logs"} <= set(detail)
    assert detail["head"]["activity"] == "reviewing ACME-4"
    assert detail["metrics"]["cells"][0] == {"key": "node", "value": "—"}
    assert [line["body"] for line in detail["logs"]] == ["hello"]


def test_detail_message_matches_the_fetched_detail():
    now = 1_700_000_000.0
    wf, _ = _blocked("blk")
    pushed = projection.detail_message(wf, now=now)
    assert pushed["type"] == "detail" and pushed["id"] == "blk"
    assert pushed["detail"] == projection.run_detail(wf, now=now)
    assert json.loads(json.dumps(pushed)) == pushed


def test_gate_question_travels_as_data_not_markup():
    wf, _ = _blocked(question="Use <script>alert(1)</script>?")
    gate = projection.run_detail(wf)["gates"][0]
    assert gate["question"] == "Use <script>alert(1)</script>?"
    assert gate["file_path"] == "docs/a.md"


def test_run_detail_lists_every_open_gate():
    wf, _ = _blocked()
    wf.gates["docs/b.md"] = GateInfo(workflow_id="abc123", file_path="docs/b.md", question="Q2?")
    paths = [gate["file_path"] for gate in projection.run_detail(wf)["gates"]]
    assert sorted(paths) == ["docs/a.md", "docs/b.md"]


def test_detail_of_a_finished_run_has_no_gates_but_keeps_its_node():
    wf = _wf(state=WorkflowState.RUNNING, current_node="write_epic")
    detail = projection.run_detail(wf)
    assert detail["gates"] == []
    assert detail["state"] == "running" and detail["node"] == "write_epic"


def test_the_head_names_the_cli_that_ran_the_last_turn():
    head = projection.head(_wf(), _tel(backend="claude", model="claude-sonnet-5"))
    assert head["cli"] == "claude claude-sonnet-5"


def test_the_head_omits_the_cli_until_a_turn_has_advertised_one():
    assert projection.head(_wf(), _tel())["cli"] == ""
    assert projection.head(_wf())["cli"] == ""
    assert projection.head(_wf(), _tel(backend="codex"))["cli"] == "codex"


def test_the_head_carries_the_whole_run_id_not_a_fragment():
    native = _wf("coder-p5cc503a7", native=True, run_id="coder-p5cc503a7")
    assert projection.head(native)["handle"] == "coder-p5cc503a7"
    docker = _wf("0123456789abcdef0123456789abcdef")
    assert projection.head(docker)["handle"] == "0123456789ab"


def test_the_row_id_truncates_a_digest_but_never_a_name():
    a = _wf("author-fwdref", native=True, run_id="author-fwdref")
    b = _wf("author-fwdname", native=True, run_id="author-fwdname")
    assert projection.row_id(a) == "author-fwdref"
    assert projection.row_id(a) != projection.row_id(b)
    assert projection.row_id(_wf("0123456789abcdef0123456789abcdef")) == "0123"


def test_exit_hint_only_on_finished_with_a_code():
    ok = projection.head(_wf("a", state=WorkflowState.FINISHED, exit_code=0))
    err = projection.head(_wf("b", state=WorkflowState.FINISHED, exit_code=1))
    running = projection.head(_wf("c", state=WorkflowState.RUNNING, exit_code=0))
    assert ok["exit_hint"] == "exited 0" and ok["exit_ok"] is True
    assert err["exit_hint"] == "exited 1" and err["exit_ok"] is False
    assert running["exit_hint"] == ""


def test_run_metrics_merges_hot_cache_and_durable_facts():
    now = 1_700_000_000.0
    wf = _wf("x", state=WorkflowState.RUNNING, run_id="x")
    tel = _tel("x", current_node="review", node_elapsed_s=720, turn_idle_s=200,
               last_beat_ts=now - 12, first_seen_ts=now - 3600, pid=99,
               run_dir="/runs/x", fired={"STUCK"})
    m = projection.metrics(wf, tel, {"span_count": 41, "error_count": 2, "gas": 3}, now=now)
    cells = {cell["key"]: cell for cell in m["cells"]}
    assert m["empty"] is False
    assert cells["node"]["value"] == "review" and cells["in node"]["value"] == "12m 00s"
    assert cells["gas"]["value"] == "3"
    assert cells["spans"]["value"] == "41"
    assert cells["errors"] == {"key": "errors", "value": "2", "cls": "bad"}
    assert cells["pid"]["value"] == "99"
    assert "alerts" not in m and m["run_dir"] == "/runs/x"


def test_run_metrics_cell_order_is_the_layout():
    now = 1_700_000_000.0
    m = projection.metrics(_wf("x", state=WorkflowState.RUNNING), _tel("x"), {}, now=now)
    assert [cell["key"] for cell in m["cells"]][:6] == [
        "node",
        "in node",
        "wait",
        "in wait",
        "in turn",
        "agent idle",
    ]


def test_wait_takes_precedence_over_stale_turn_details() -> None:
    tel = _tel(
        "x",
        current_node="write_story",
        node_elapsed_s=7200,
        turn_active=False,
        turn_idle_s=1,
        wait_kind="operator",
        wait_elapsed_s=3600,
    )

    row = projection.run_row(_wf("x", state=WorkflowState.RUNNING), tel)

    assert row["mini"] == "waiting operator 1.0h"
    assert row["wait_kind"] == "operator"
    assert row["turn_active"] is False


def test_run_metrics_empty_without_any_telemetry():
    assert projection.metrics(_wf("x", state=WorkflowState.RUNNING))["empty"] is True


def test_log_trail_newest_first_with_severity_classes():
    logs = [
        {"ts": 1_700_000_000.0, "severity": "ERROR", "node": "review", "body": "boom"},
        {"ts": 1_699_999_990.0, "severity": "INFO", "node": "plan", "body": "ok"},
    ]
    lines = projection.log_lines(logs)
    assert [line["body"] for line in lines] == ["boom", "ok"]
    assert lines[0]["cls"] == "bad" and lines[0]["level"] == "ERRO"
    assert lines[1]["cls"] == ""


def test_log_trail_is_capped():
    lines = projection.log_lines([{"ts": 0.0, "body": str(i)} for i in range(500)])
    assert len(lines) == projection.LOG_TRAIL_LIMIT


def test_repo_entries_group_checkouts_under_their_container():
    wf_a = _wf("a", name="coder-001", workflow_type="coder", state=WorkflowState.RUNNING)
    wf_b = _wf("b", name="author-002", workflow_type="author", state=WorkflowState.IDLE)
    groups = projection.repo_entries([(wf_a, ["acme", "globex"]), (wf_b, [])])
    assert [g["container"] for g in groups] == ["a", "b"]
    assert [r["label"] for r in groups[0]["repos"]] == ["coder-001/acme", "coder-001/globex"]
    assert groups[0]["type"] == "coder"
    assert groups[1]["repos"] == [{"repo": "", "label": "author-002"}]


def test_repo_entries_empty_when_nothing_is_running():
    assert projection.repo_entries([]) == []


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(list(globals().items())):
        if not name.startswith("test_") or not callable(fn):
            continue
        try:
            fn()
            print(f"PASS  {name}")
        except Exception as exc:  # noqa: BLE001 - report and keep going
            failed += 1
            print(f"FAIL  {name}: {type(exc).__name__}: {exc}")
    total = len([n for n in globals() if n.startswith("test_")])
    print(f"\n{total - failed}/{total} passed")
    raise SystemExit(1 if failed else 0)


def test_a_host_run_names_the_directory_it_runs_in_as_its_repo():
    host = _wf("okf-book-r1", native=True, run_id="okf-book-r1", workspace_volume="/work/acme")
    declared = _wf("okf-book-r2", native=True, repo_name="globex", repo_branch="main", workspace_volume="/work/acme")
    container = _wf("abc123", workspace_volume="workspace-vol")

    assert projection.repo_label(host) == "acme"
    assert projection.repo_label(declared) == "globex@main"
    assert projection.repo_label(container) == "—"


def _transcript_row(
    update: dict, ts: float = 100.0, node: str = "implement", slug: str = "001-00001-implement"
) -> dict:
    return {
        "kind": "transcript", "ts": ts, "node": node, "parent": "", "slug": slug,
        "key": f"{slug}:{ts}", "update": update,
    }


def _entries(lines: list[dict]) -> list[dict]:
    return [entry for line in lines if line["kind"] == "turn" for entry in line["entries"]]


def _turn_span(slug: str, start: float, end: float, status: str = "OK") -> dict:
    return {
        "kind": "span", "ts": end, "start_ts": start, "end_ts": end, "status": status,
        "node": "implement", "name": "agent_turn", "span_id": f"span-{slug}", "slug": slug,
    }


def _text(kind: str, text: str) -> dict:
    return {"sessionUpdate": kind, "content": {"type": "text", "text": text}}


def test_history_lines_render_the_prompt_as_a_collapsed_user_message():
    [line] = projection.history_lines([_transcript_row(_text("user_message_chunk", "do it"))])
    assert line["kind"] == "turn"
    assert line["node"] == "implement"
    [entry] = line["entries"]
    assert entry == {
        "kind": "message", "role": "user", "text": "do it", "collapsed": True, "key": "001-00001-implement:100.0"
    }


def test_history_lines_render_agent_messages_and_thoughts():
    lines = projection.history_lines([
        _transcript_row(_text("agent_message_chunk", "done")),
        _transcript_row(_text("agent_thought_chunk", "hmm")),
    ])
    entries = _entries(lines)
    assert [(entry["role"], entry["text"]) for entry in entries] == [
        ("assistant", "done"), ("thought", "hmm"),
    ]
    assert not any(entry["collapsed"] for entry in entries)


def test_history_lines_render_a_tool_call_with_its_input_and_result():
    update = {
        "sessionUpdate": "tool_call", "toolCallId": "t1", "title": "Read a.py", "kind": "read",
        "status": "completed", "rawInput": {"file_path": "a.py"},
        "content": [{"type": "content", "content": {"type": "text", "text": "print(1)"}}],
    }
    [entry] = _entries(projection.history_lines([_transcript_row(update)]))
    assert entry["kind"] == "tool"
    assert entry["name"] == "Read a.py"
    assert entry["summary"] == "read · completed"
    assert entry["failed"] is False
    assert '"file_path": "a.py"' in entry["detail"]
    assert entry["result"] == "print(1)"


def test_history_lines_mark_a_failed_tool_call():
    update = {"sessionUpdate": "tool_call_update", "toolCallId": "t1", "status": "failed"}
    [entry] = _entries(projection.history_lines([_transcript_row(update)]))
    assert entry["failed"] is True


def test_history_lines_render_a_diff_item_with_path_and_both_texts():
    update = {
        "sessionUpdate": "tool_call", "toolCallId": "t1", "title": "Edit a.py", "kind": "edit",
        "status": "completed",
        "content": [{"type": "diff", "path": "a.py", "oldText": "x = 1", "newText": "x = 2"}],
    }
    [entry] = _entries(projection.history_lines([_transcript_row(update)]))
    result = entry["result"]
    assert "a.py" in result
    assert "x = 1" in result
    assert "x = 2" in result


def test_history_lines_render_a_plan_as_a_checklist():
    update = {
        "sessionUpdate": "plan",
        "entries": [
            {"content": "write tests", "priority": "high", "status": "completed"},
            {"content": "ship", "priority": "low", "status": "pending"},
        ],
    }
    [entry] = _entries(projection.history_lines([_transcript_row(update)]))
    assert entry["role"] == "plan"
    assert entry["text"] == "- [x] write tests\n- [ ] ship"


def test_history_lines_render_a_truncation_marker_as_a_divider():
    update = {"sessionUpdate": "truncated", "bytes": 99}
    [entry] = _entries(projection.history_lines([_transcript_row(update)]))
    assert entry["kind"] == "divider"
    assert "99" in entry["label"]


def test_two_slugs_form_two_turn_groups_with_their_own_entries():
    a, b = "001-00001-plan", "001-00002-implement"
    lines = projection.history_lines([
        _transcript_row(_text("agent_message_chunk", "b2"), 4.0, slug=b),
        _transcript_row(_text("agent_message_chunk", "a1"), 1.0, slug=a),
        _transcript_row(_text("agent_message_chunk", "b1"), 3.0, slug=b),
    ])
    turns = [line for line in lines if line["kind"] == "turn"]
    assert not [line for line in lines if line["kind"] == "transcript"]
    assert [line["slug"] for line in turns] == [b, a]
    assert [line["key"] for line in turns] == [b, a]
    assert [[e["text"] for e in line["entries"]] for line in turns] == [["b1", "b2"], ["a1"]]


def test_entries_in_a_turn_are_chronological_and_keyed():
    rows = [
        _transcript_row(_text("agent_message_chunk", text), ts) for text, ts in
        (("third", 3.0), ("first", 1.0), ("second", 2.0))
    ]
    [line] = projection.history_lines(rows)
    assert [e["text"] for e in line["entries"]] == ["first", "second", "third"]
    assert [e["key"] for e in line["entries"]] == [row["key"] for row in sorted(rows, key=lambda r: r["ts"])]


def test_a_matching_agent_turn_span_supplies_status_and_duration_and_is_marked_absorbed():
    slug = "001-00001-implement"
    lines = projection.history_lines([
        _turn_span(slug, 10.0, 75.0, "ERROR"),
        _transcript_row(_text("agent_message_chunk", "hi"), 20.0),
        {"kind": "span", "ts": 80.0, "start_ts": 70.0, "end_ts": 80.0, "status": "OK",
         "node": "implement", "name": "plan", "span_id": "other", "slug": ""},
    ])
    turn = next(line for line in lines if line["kind"] == "turn")
    assert turn["status"] == "failed"
    assert turn["cls"] == "bad"
    assert turn["duration"] == projection.fmt_duration(65.0)
    assert turn["ts"] == projection.fmt_ts(75.0)
    spans = {line["body"].split(" · ")[0]: line for line in lines if line["kind"] == "span"}
    assert spans["agent_turn"]["absorbed"] is True
    assert "absorbed" not in spans["plan"]


def test_a_successful_span_marks_the_turn_done():
    slug = "001-00001-implement"
    lines = projection.history_lines([
        _turn_span(slug, 10.0, 12.0), _transcript_row(_text("agent_message_chunk", "hi"), 11.0),
    ])
    [turn] = [line for line in lines if line["kind"] == "turn"]
    assert turn["status"] == "done"
    assert turn["cls"] == ""


def test_a_retried_turn_spans_its_attempts_and_takes_the_last_ones_status():
    slug = "001-00001-implement"
    retry = {**_turn_span(slug, 40.0, 50.0), "span_id": "retry"}
    lines = projection.history_lines([
        retry,
        _turn_span(slug, 10.0, 30.0, "ERROR"),
        _transcript_row(_text("agent_message_chunk", "hi"), 20.0),
    ])
    turn = next(line for line in lines if line["kind"] == "turn")
    assert turn["status"] == "done"
    assert turn["duration"] == projection.fmt_duration(40.0)
    assert turn["ts"] == projection.fmt_ts(50.0)
    assert all(line.get("absorbed") for line in lines if line["kind"] == "span")


def test_a_slug_without_a_span_is_running_from_its_first_line():
    lines = projection.history_lines(
        [
            _transcript_row(_text("agent_message_chunk", "b"), 130.0),
            _transcript_row(_text("agent_message_chunk", "a"), 100.0),
        ],
    )
    [turn] = lines
    assert turn["status"] == "running"
    assert turn["cls"] == ""
    assert turn["duration"] is None
    assert turn["started_ts"] == 100.0
    assert turn["ts"] == projection.fmt_ts(130.0)


def test_a_span_without_a_visit_slug_stays_a_plain_span_line():
    lines = projection.history_lines([
        {"kind": "span", "ts": 9.0, "start_ts": 1.0, "end_ts": 9.0, "status": "OK",
         "node": "implement", "name": "agent_turn", "span_id": "x", "slug": ""},
        _transcript_row(_text("agent_message_chunk", "hi"), 5.0),
    ])
    assert sorted(line["kind"] for line in lines) == ["span", "turn"]
    assert "absorbed" not in next(line for line in lines if line["kind"] == "span")
    assert next(line for line in lines if line["kind"] == "turn")["status"] == "running"


def test_running_node_names_the_node_and_its_wait():
    wf = _wf()
    tel = _tel(current_node="await_operator", node_elapsed_s=30.0, wait_kind="operator", wait_elapsed_s=125.0)
    assert projection.running_node(wf, tel, now=1000.0) == {
        "node": "await_operator",
        "flow": "",
        "state": "",
        "elapsed_s": 30.0,
        "wait_kind": "operator",
        "wait_elapsed_s": 125.0,
        "since_ts": 875.0,
        "node_since_ts": 970.0,
    }


def test_running_node_names_the_flow_and_state_its_step_runs_in():
    tel = _tel(
        current_node="ensure_stack",
        current_flow="qa",
        current_state="start",
        node_elapsed_s=5.0,
    )
    running = projection.running_node(_wf(), tel, now=1000.0)
    assert running is not None
    assert (running["flow"], running["state"], running["node"]) == ("qa", "start", "ensure_stack")


def test_running_node_is_none_when_the_run_finished_or_names_no_node():
    assert projection.running_node(_wf(), _tel(current_node="x", terminal="terminal", terminal_ts=time.time())) is None
    assert projection.running_node(_wf(), _tel(current_node="")) is None


def test_run_detail_carries_the_running_node():
    detail = projection.run_detail(_wf(), _tel(current_node="build", node_elapsed_s=12.0))
    assert detail["running"]["node"] == "build"
    assert detail["running"]["wait_kind"] == ""


def test_the_row_says_whether_a_sidecar_is_connected_by_reading_the_hub():
    from groom import sidecar_hub

    class _Socket:
        async def send_json(self, data):
            pass

    wf = _wf("abc123def456")
    sidecar_hub.CONNECTIONS.clear()
    try:
        assert projection.run_row(wf)["sidecar"] is False
        sidecar_hub.register(sidecar_hub.SidecarConnection("abc123def456", _Socket()))
        assert projection.run_row(wf)["sidecar"] is True
        sidecar_hub.CONNECTIONS.clear()
        assert projection.run_row(wf)["sidecar"] is False
    finally:
        sidecar_hub.CONNECTIONS.clear()


def test_a_native_row_claims_the_sidecar_connected_for_its_run():
    from groom import sidecar_hub

    class _Socket:
        async def send_json(self, data):
            pass

    sidecar_hub.CONNECTIONS.clear()
    try:
        sidecar_hub.register(sidecar_hub.SidecarConnection("abc123", _Socket()))
        assert [projection.run_row(_wf(cid, native=True))["sidecar"] for cid in ("abc123", "other1")] == [True, False]
    finally:
        sidecar_hub.CONNECTIONS.clear()
