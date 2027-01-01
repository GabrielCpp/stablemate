from __future__ import annotations

import re
import time
from collections.abc import Iterator
from contextlib import contextmanager

from test_breakdown_dynamic import (
    _UNAVAILABLE,
    _live,
    _open,
    _pick_run,
    _scan,
    _view,
    teardown_module,  # noqa: F401
)

RUN = "breakdown-sessions-demo"
FLOW_TABLE = "Time and cost per flow"
ITEM_TABLE = "Time and cost per work item"


def _span(
    span_id: str,
    *,
    name: str,
    kind: str = "",
    depth: int | None = None,
    start_ts: float,
    end_ts: float,
    parent: str = "",
    node: str = "",
    work_id: str = "",
    session_id: str = "",
    usd: float | None = None,
) -> dict:
    attrs: dict = {}
    if kind:
        attrs["workhorse.span_kind"] = kind
    if depth is not None:
        attrs["workhorse.depth"] = depth
    if node:
        attrs["workhorse.node"] = node
    if work_id:
        attrs["work_id"] = work_id
    if session_id:
        attrs["session.id"] = session_id
    if usd is not None:
        attrs["total_cost_usd"] = usd
        attrs["backend"] = "claude"
        attrs["duration_ms"] = (end_ts - start_ts) * 1000.0
    return {
        "run_id": RUN,
        "workflow": "coder",
        "repo": "acme",
        "branch": "main",
        "run_dir": "",
        "status": "OK",
        "trace_id": "1" * 32,
        "span_id": span_id,
        "parent_id": parent,
        "name": name,
        "start_ts": start_ts,
        "end_ts": end_ts,
        "node": node or name,
        "attrs": attrs,
    }


@contextmanager
def _seeded_sessions(
    *,
    running_work_id: str = "",
    turn_active: bool | None = None,
    session_id: str = "",
    wait_kind: str = "",
) -> Iterator[None]:
    from groom import state, store
    from groom.models import RunTelemetry, WorkflowContainer, WorkflowState

    t0 = time.time() - 600.0
    spans = [
        _span("f1", name="builder", depth=0, start_ts=t0 + 1, end_ts=t0 + 250, work_id="alpha"),
        _span("st1", name="work", kind="state", depth=1, parent="f1", start_ts=t0 + 2, end_ts=t0 + 240, work_id="alpha"),
        _span("n1", name="build", parent="st1", start_ts=t0 + 5, end_ts=t0 + 45, work_id="alpha"),
        _span("t1", name="agent_turn", parent="n1", node="build", start_ts=t0 + 6, end_ts=t0 + 44, work_id="alpha", session_id="ses_alpha_first_00001", usd=0.50),
        _span("n2", name="build", parent="st1", start_ts=t0 + 50, end_ts=t0 + 90, work_id="alpha"),
        _span("t2", name="agent_turn", parent="n2", node="build", start_ts=t0 + 51, end_ts=t0 + 89, work_id="alpha", session_id="ses_alpha_first_00001", usd=0.40),
        _span("n3", name="build", parent="st1", start_ts=t0 + 95, end_ts=t0 + 140, work_id="alpha"),
        _span("t3", name="agent_turn", parent="n3", node="build", start_ts=t0 + 96, end_ts=t0 + 139, work_id="alpha", session_id="ses_alpha_reset_00002", usd=0.60),
        _span("chk", name="checks", parent="st1", start_ts=t0 + 145, end_ts=t0 + 165, work_id="alpha"),
        _span("out_f", name="setup", depth=0, start_ts=t0 + 260, end_ts=t0 + 295),
        _span("out_st", name="prep", kind="state", depth=1, parent="out_f", start_ts=t0 + 261, end_ts=t0 + 294),
        _span("out_a", name="plan", parent="out_st", start_ts=t0 + 262, end_ts=t0 + 280),
        _span("out_t", name="agent_turn", parent="out_a", node="plan", start_ts=t0 + 263, end_ts=t0 + 279, session_id="ses_outside_00003", usd=0.25),
        _span("out_s", name="seed", parent="out_st", start_ts=t0 + 281, end_ts=t0 + 290),
    ]
    store.insert_spans(spans)
    prev_wf = state.WORKFLOWS.get(RUN)
    prev_run = state.RUNS.get(RUN)
    is_live = bool(running_work_id or turn_active is not None or wait_kind)
    state.upsert_workflow(
        RUN,
        name=RUN,
        workflow_type="coder",
        repo_name="acme",
        repo_branch="main",
        current_node="review" if turn_active else ("lint" if is_live else ""),
        activity="running" if is_live else "",
        run_id=RUN,
        state=WorkflowState.RUNNING,
        native=True,
    )
    if is_live:
        state.RUNS[RUN] = RunTelemetry(
            run_id=RUN,
            workflow="coder",
            current_node="review" if turn_active else "lint",
            current_flow="builder",
            current_state="work",
            current_work_id=running_work_id,
            node_elapsed_s=24.0,
            turn_active=turn_active,
            turn_session_id=session_id,
            wait_kind=wait_kind,
            wait_elapsed_s=15.0 if wait_kind else 0.0,
            last_beat_ts=time.time(),
        )
    else:
        state.RUNS[RUN] = RunTelemetry(
            run_id=RUN,
            workflow="coder",
            terminal="terminal",
            terminal_ts=time.time() - 5.0,
            last_beat_ts=time.time() - 5.0,
        )
    try:
        yield
    finally:
        if prev_wf is None:
            state.WORKFLOWS.pop(RUN, None)
        else:
            state.WORKFLOWS[RUN] = prev_wf
        if prev_run is None:
            state.RUNS.pop(RUN, None)
        else:
            state.RUNS[RUN] = prev_run
        store.delete_run_telemetry(RUN)


def _install_clipboard_spy(page) -> None:
    page.evaluate(
        """() => {
          window.__copied = [];
          Object.defineProperty(navigator, 'clipboard', {
            configurable: true,
            value: { writeText: (t) => { window.__copied.push(t); return Promise.resolve(); } },
          });
        }"""
    )


def test_by_flow_and_by_work_item_show_visit_ordered_sessions_blank_non_agent_and_copy():
    from playwright.sync_api import expect

    live = _live()
    assert live is not None, _UNAVAILABLE
    with _seeded_sessions():
        page = _open(live)
        try:
            _install_clipboard_spy(page)
            _pick_run(page, RUN)

            flow = page.get_by_role("table", name=FLOW_TABLE)
            flow.get_by_role("button", name="Expand work", exact=True).click()
            build_row = flow.get_by_role("row", name=re.compile(r"\bbuild\b"))
            ids = build_row.locator(".sess-id").all_inner_texts()
            assert ids == ["ses_alpha_first_00001", "ses_alpha_reset_00002"]
            assert build_row.locator(".sess-id").first.get_attribute("title") == "ses_alpha_first_00001"
            checks_row = flow.get_by_role("row", name=re.compile(r"\bchecks\b"))
            expect(checks_row.locator(".sess-id")).to_have_count(0)
            expect(checks_row.get_by_role("button")).to_have_count(0)

            build_row.get_by_role("button", name="Copy session ses_alpha_reset_00002").click()
            assert page.evaluate("() => window.__copied") == ["ses_alpha_reset_00002"]
            assert _scan(page) == []

            _view(page, "By work item").click()
            items = page.get_by_role("table", name=ITEM_TABLE)
            items.get_by_role("button", name="Expand alpha", exact=True).click()
            items.get_by_role("button", name="Expand builder", exact=True).click()
            items.get_by_role("button", name="Expand work", exact=True).click()
            item_build = items.get_by_role("row", name=re.compile(r"\bbuild\b"))
            assert item_build.locator(".sess-id").all_inner_texts() == [
                "ses_alpha_first_00001",
                "ses_alpha_reset_00002",
            ]
            item_checks = items.get_by_role("row", name=re.compile(r"\bchecks\b"))
            expect(item_checks.locator(".sess-id")).to_have_count(0)

            items.get_by_role("button", name="Expand outside any work item", exact=True).click()
            items.get_by_role("button", name="Expand setup", exact=True).click()
            items.get_by_role("button", name="Expand prep", exact=True).click()
            out_plan = items.get_by_role("row", name=re.compile(r"\bplan\b"))
            assert out_plan.locator(".sess-id").all_inner_texts() == ["ses_outside_00003"]
            out_seed = items.get_by_role("row", name=re.compile(r"\bseed\b"))
            expect(out_seed.locator(".sess-id")).to_have_count(0)

            out_plan.get_by_role("button", name="Copy session ses_outside_00003").click()
            assert page.evaluate("() => window.__copied")[-1] == "ses_outside_00003"
            assert _scan(page) == []
        finally:
            page.close()


def test_live_agent_turn_shows_active_session_in_by_flow_and_active_work_item():
    from playwright.sync_api import expect

    live = _live()
    assert live is not None, _UNAVAILABLE
    with _seeded_sessions(running_work_id="alpha", turn_active=True, session_id="ses_live_turn_777"):
        page = _open(live)
        try:
            _install_clipboard_spy(page)
            _pick_run(page, RUN)

            flow = page.get_by_role("table", name=FLOW_TABLE)
            flow_cur = flow.locator("tr.cur")
            expect(flow_cur).to_contain_text("review")
            expect(flow_cur).to_contain_text(re.compile(r"running\s+\d+\s?(s|m|h)"))
            assert flow_cur.locator(".sess-id").all_inner_texts() == ["ses_live_turn_777"]

            _view(page, "By work item").click()
            items = page.get_by_role("table", name=ITEM_TABLE)
            live_row = items.get_by_role("row", name=re.compile(r"review"))
            expect(live_row).to_contain_text(re.compile(r"running\s+\d+\s?(s|m|h)"))
            assert live_row.locator(".sess-id").all_inner_texts() == ["ses_live_turn_777"]
            live_row.get_by_role("button", name="Copy session ses_live_turn_777").click()
            assert page.evaluate("() => window.__copied") == ["ses_live_turn_777"]
            assert _scan(page) == []
        finally:
            page.close()


def test_live_non_agent_step_and_wait_show_no_session_in_either_view():
    from playwright.sync_api import expect

    live = _live()
    assert live is not None, _UNAVAILABLE
    with _seeded_sessions(running_work_id="alpha", turn_active=False, session_id="ses_ignored", wait_kind="operator"):
        page = _open(live)
        try:
            _pick_run(page, RUN)

            flow = page.get_by_role("table", name=FLOW_TABLE)
            flow_cur = flow.locator("tr.cur")
            expect(flow_cur).to_contain_text("lint")
            expect(flow_cur).to_contain_text("waiting on the operator")
            expect(flow_cur.locator(".sess-id")).to_have_count(0)
            expect(flow_cur.get_by_role("button")).to_have_count(0)

            _view(page, "By work item").click()
            items = page.get_by_role("table", name=ITEM_TABLE)
            live_row = items.get_by_role("row", name=re.compile(r"lint"))
            expect(live_row).to_contain_text("waiting on the operator")
            expect(live_row).to_contain_text(re.compile(r"\d+\s?(s|m|h)"))
            expect(live_row.locator(".sess-id")).to_have_count(0)
            expect(live_row.get_by_role("button")).to_have_count(0)
        finally:
            page.close()
