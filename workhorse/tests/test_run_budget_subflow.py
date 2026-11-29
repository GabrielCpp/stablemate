"""A wait taken inside a sub-flow counts once against the run's `WORKHORSE_MAX_RUNTIME_S`."""
from __future__ import annotations

import tempfile
from dataclasses import replace
from typing import Any

from _fakes import FakeBackend, FakeClock
from test_run_budget import _env, _is_over, _parked_env
from workhorse.artifacts import ArtifactWriter
from workhorse.pyflow.engine import RunEnv
from workhorse.pyflow.park import park_on
from workhorse.runner.failure import BackendInvocationError


def _sub_env(env: RunEnv, node_id: str) -> RunEnv:
    return replace(env, writer=env.writer.subscope(node_id, "Budgeted"))


def _capped_turn(env: RunEnv, wait_s: float) -> None:
    calls = {"n": 0}

    def capped_once(*args: Any, **kwargs: Any) -> Any:
        calls["n"] += 1
        if calls["n"] == 1:
            raise BackendInvocationError("spending cap reached", transient=True)
        return "ok"

    runner = env.agent_runner
    assert runner is not None
    runner = replace(
        runner,
        backend=FakeBackend(capped_once),
        resilience=runner.resilience.with_overrides(
            cap_default_wait_s=wait_s, cap_wait_margin_s=0, cap_probe_s=0
        ),
    )
    runner.turn("p", "n", None, timeout=runner.resilience.result_timeout_s)


def _clock_at(env: RunEnv, started: float, offset_s: float) -> None:
    env.clock.sleep(offset_s - (env.clock.now().timestamp() - started))


def test_a_cap_wait_inside_a_sub_flow_is_refunded_to_the_sub_flow_and_its_parent():
    budget_s, waited_s = 600.0, 10_800.0
    with tempfile.TemporaryDirectory() as tmp:
        clock = FakeClock()
        env, started = _env(tmp, clock, budget_s)
        sub = _sub_env(env, "child")
        _capped_turn(sub, waited_s)

        assert env.writer.cap_waited_s == waited_s
        _clock_at(env, started, budget_s + waited_s - 1)
        assert not _is_over(sub)
        assert not _is_over(env)


def test_an_answered_operator_wait_inside_a_sub_flow_is_refunded_to_its_parent():
    budget_s, parked_s = 6000.0, 2400.0
    with tempfile.TemporaryDirectory() as tmp:
        env, gate, started = _parked_env(tmp, parked_s, budget_s)
        sub = _sub_env(env, "child")
        park_on(gate, sub, kind="operator")

        assert env.writer.operator_waited_s == parked_s
        assert ArtifactWriter.resume(env.writer.run_dir).operator_waited_s == parked_s
        _clock_at(env, started, budget_s + parked_s - 1)
        assert not _is_over(env)
        assert not _is_over(sub)


def test_waits_two_sub_flows_deep_reach_the_root():
    budget_s = 600.0
    with tempfile.TemporaryDirectory() as tmp:
        clock = FakeClock()
        env, started = _env(tmp, clock, budget_s)
        inner = _sub_env(_sub_env(env, "outer"), "inner")
        _capped_turn(inner, 1000.0)
        inner.writer.record_operator_wait(500.0)

        assert env.writer.cap_waited_s == 1000.0
        assert env.writer.operator_waited_s == 500.0
        _clock_at(env, started, budget_s + 1500.0 - 1)
        assert not _is_over(inner)
        assert not _is_over(env)


def test_a_sub_flow_still_dies_past_the_deadline_plus_its_waits():
    budget_s, waited_s = 600.0, 10_800.0
    with tempfile.TemporaryDirectory() as tmp:
        clock = FakeClock()
        env, started = _env(tmp, clock, budget_s)
        sub = _sub_env(env, "child")
        _capped_turn(sub, waited_s)

        _clock_at(env, started, budget_s + waited_s + 1)
        assert _is_over(sub)
        assert _is_over(env)

