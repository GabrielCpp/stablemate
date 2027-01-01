"""Tests for strict fail-on-skip mode in `ostler.book.strict` and `ostler.book.runner`."""

from __future__ import annotations

from datetime import date
from typing import Any, Iterable

import pytest

from ostler.book import runner, strict
from ostler.book.backstage import CannotArrange
from ostler.book.journey import Given, Journey, JourneyResult, StepResult
from ostler.book.model import Model
from ostler.book.outcome import Done, Outcome
from ostler.book.surface import Surface


class _StubModel(Model):
    def __init__(self, today: date) -> None:
        self.today = today

    def rows(self) -> tuple[object, ...]:
        return ()

    def describe(self) -> str:
        return "empty"

    def copy(self) -> _StubModel:
        return _StubModel(self.today)

    def perform(self, request: object) -> Outcome:
        return Done()


class _CannotArrangeSurface(Surface):
    name = "stub"

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def perform(self, step: Any) -> Outcome:
        raise CannotArrange("staging lacks backstage seed")

    def rows(self) -> tuple[object, ...]:
        return ()

    def reset(self) -> None:
        pass


class _StepJourney(Journey):
    def steps(self, today: date) -> Iterable[object]:
        yield "seed-account"


class _GivenJourney(Journey):
    given = (Given("seed-account"),)

    def steps(self, today: date) -> Iterable[object]:
        yield "after-given"


def test_default_cannot_arrange_skips_when_strict_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(strict.FAIL_ON_SKIP_ENV, raising=False)
    res = runner.walk(_StepJourney, _StubModel(date(2026, 12, 29)), _CannotArrangeSurface())
    assert res.ok is True
    assert res.verdict == "SKIP"
    assert res.skipped == "staging lacks backstage seed"


def test_explicit_fail_on_skip_turns_cannot_arrange_into_hard_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(strict.FAIL_ON_SKIP_ENV, raising=False)
    res = runner.walk(_StepJourney, _StubModel(date(2026, 12, 29)), _CannotArrangeSurface(), fail_on_skip=True)
    assert res.ok is False
    assert res.verdict == "FAIL"
    assert res.skipped == ""
    assert "fail-on-skip" in res.steps[0].note

    given_res = runner.walk(_GivenJourney, _StubModel(date(2026, 12, 29)), _CannotArrangeSurface(), fail_on_skip=True)
    assert given_res.ok is False
    assert given_res.verdict == "FAIL"
    assert len(given_res.steps) == 1

    blk = runner.blocked(_StepJourney, _CannotArrangeSurface(), "cannot reset", fail_on_skip=True)
    assert blk.ok is False
    assert blk.verdict == "FAIL"
    assert "cannot reset" in blk.steps[0].note


def test_env_var_enables_strict_mode_and_explicit_false_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(strict.FAIL_ON_SKIP_ENV, "1")
    res = runner.walk(_StepJourney, _StubModel(date(2026, 12, 29)), _CannotArrangeSurface())
    assert res.ok is False
    assert res.verdict == "FAIL"

    blk = runner.blocked(_StepJourney, _CannotArrangeSurface(), "no backstage")
    assert blk.ok is False
    assert blk.verdict == "FAIL"

    relaxed = runner.walk(_StepJourney, _StubModel(date(2026, 12, 29)), _CannotArrangeSurface(), fail_on_skip=False)
    assert relaxed.ok is True
    assert relaxed.verdict == "SKIP"


def test_enforce_result_fails_skipped_steps_when_strict(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(strict.FAIL_ON_SKIP_ENV, "true")
    jr = JourneyResult(_StepJourney, "stub")
    jr.steps.append(StepResult(_StepJourney, None, None, (), (), True, "skipped: needs the stand-in", skipped="needs the stand-in"))
    enforced = strict.enforce_result(jr)
    assert enforced.ok is False
    assert enforced.verdict == "FAIL"
    assert enforced.skipped == ""
    assert "needs the stand-in" in enforced.steps[0].note
