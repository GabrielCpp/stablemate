"""Tests for a story whose services sit on separate stacks: the run holds one copy of each and asks nobody."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest

from _workspace import run_git
from ostler import stack as ostler_stack
from ostler.environments import runtime
from ostler.qa import devices
from ostler.qa.outcome import QaOutcome
from workhorse._vendor.stablemate_core import config

from workhorse_workflows.coder.qa import base
from workhorse_workflows.coder.qa.stack import ensure_stack, hold_copy, release_copy, stack_target
from workhorse_workflows.coder.qa.value import BookDecisions, BookPlan, BookPlay, BookReadings, DependentPlays, StackTarget

LOG = logging.getLogger(__name__)
SERVICE = "from ostler.servicebook import Service\n\nservice = Service(name={name!r}, about='x', entries=(), format=1)\n"
STACK = "services:\n  {name}:\n    about: the service\n    define: services/{name}.yml.j2\n"


@pytest.fixture
def code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The checkout of `acme`, whose services `api` and `web` share a stack. The service `phone` of `globex` has its own."""
    artifacts, checkout = tmp_path / "artifacts", tmp_path / "acme"
    for folder in (artifacts, checkout, tmp_path / "globex"):
        folder.mkdir()
        run_git(folder, "init", "-q", "-b", "main")
    for repo, services in {"acme": ["api", "web"], "globex": ["phone"]}.items():
        stack = artifacts / "services" / repo / "stack"
        (stack / "services").mkdir(parents=True)
        (stack / "stack.yml").write_text(STACK.format(name=services[0]), encoding="utf-8")
        (stack / "services" / f"{services[0]}.yml.j2").write_text("image: alpine:3.20\n", encoding="utf-8")
        for name in services:
            book = artifacts / "services" / repo / name
            book.mkdir()
            (book / "service.py").write_text(SERVICE.format(name=name), encoding="utf-8")
    settings = tmp_path / "config.toml"
    settings.write_text(f'[workspaces]\nteam = ["{checkout}", "{tmp_path / "globex"}"]\n', encoding="utf-8")
    monkeypatch.setenv(config.ARTIFACTS_DIR_ENV, str(artifacts))
    monkeypatch.setenv(config.CONFIG_PATH_ENV, str(settings))
    monkeypatch.setenv(runtime.HOME_ENV, str(tmp_path / "env-home"))
    return checkout


@pytest.fixture
def target(code: Path) -> StackTarget:
    return stack_target(LOG, "S", "qa-1", repo_dir=str(code), services=["api", "phone", "web"])


def test_each_separate_stack_gets_its_own_copy_with_its_services(target: StackTarget) -> None:
    assert [(held.lease, held.services) for held in target.copies] == [("qa-1-acme", ["api", "web"]), ("qa-1-globex", ["phone"])]
    assert target.copy_of("web").lease == "qa-1-acme"
    assert target.copy_of("phone").env != target.copy_of("api").env
    assert target.env == {}


def test_services_on_one_stack_share_the_runs_own_copy(code: Path) -> None:
    target = stack_target(LOG, "S", "qa-1", repo_dir=str(code), services=["api", "web"])

    assert [(held.lease, held.services) for held in target.copies] == [("qa-1", ["api", "web"])]
    assert target.env == target.copies[0].env != {}


def test_every_copy_is_brought_up_held_and_released(code: Path, target: StackTarget, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, str]] = []

    def up(_root: Path, *, lease: str, near: Path, targets: list[str], **_kw: Any) -> QaOutcome:
        calls.append((lease, near.name))
        assert targets == [near.name]
        return QaOutcome(True, "up", {})

    def down(_root: Path, *, lease: str, **_kw: Any) -> QaOutcome:
        calls.append(("down", lease))
        return QaOutcome(True, "down", {"torn_down": "yes"})

    monkeypatch.setattr(ostler_stack, "lease_up", up)
    monkeypatch.setattr(ostler_stack, "lease_down", down)
    monkeypatch.setattr(ostler_stack, "hold", lambda *_a, **_k: True)
    monkeypatch.setattr(ostler_stack, "is_up", lambda _root, lease, **_k: lease == "qa-1-acme")
    monkeypatch.setattr(devices, "bring_up_book_devices", lambda *_a, **_k: [])

    assert ensure_stack(LOG, target, repo_dir=str(code)).ready == "yes"
    assert hold_copy(LOG, target, repo_dir=str(code)) is False
    assert release_copy(LOG, target, repo_dir=str(code)).torn_down == "yes"
    assert calls == [("qa-1-acme", "acme"), ("qa-1-globex", "globex"), ("down", "qa-1-acme"), ("down", "qa-1-globex")]


def test_each_book_is_played_on_the_copy_of_its_service(target: StackTarget, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    played: list[tuple[str, str]] = []
    reached: list[tuple[str, str]] = []

    def book_run(_log: Any, service: str, _only: Any, copy: str, *_a: Any, **_k: Any) -> BookPlay:
        played.append((service, copy))
        return BookPlay()

    def play_dependents(_log: Any, service: str, _books: Any, copy: str, *_a: Any, **_k: Any) -> DependentPlays:
        reached.append((service, copy))
        return DependentPlays()

    def read_books(_log: Any, services: list[str], *_a: Any, **_k: Any) -> BookReadings:
        return BookReadings(
            decisions={name: BookDecisions() for name in services}, plans={name: BookPlan(service=name, only=["Call"]) for name in services}
        )

    monkeypatch.setattr(base, "read_books", read_books)
    monkeypatch.setattr(base, "book_run", book_run)
    monkeypatch.setattr(base, "play_dependents", play_dependents)

    base.play_base(LOG, ["api", "phone"], target, str(tmp_path / "spec"))

    assert played == reached == [("api", "qa-1-acme"), ("phone", "qa-1-globex")]
