"""Tests for the devices and the phone kit.qa.runner brings up beside a book's stack copy."""
from __future__ import annotations

import logging
from pathlib import Path

import pytest
import yaml

from ostler import stack as ostler_stack
from ostler.environments import runtime
from ostler.qa import devices as qa_devices
from ostler.qa.outcome import QaOutcome

from workhorse_workflows.kit.qa import runner

LOG = logging.getLogger(__name__)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(runtime.HOME_ENV, str(tmp_path / "env-home"))
    root = tmp_path / "acme"
    (root / ".git").mkdir(parents=True)
    (root / "agents.yml").write_text("book:\n  home: repo\n", encoding="utf-8")
    book = root / "services" / "web"
    (book / "ops").mkdir(parents=True)
    (book / "ops" / "web.yml.j2").write_text("image: nginx\n", encoding="utf-8")
    (book / "ops" / "stack.yml").write_text(yaml.safe_dump({"services": {
        "web": {"about": "the web app", "define": "web.yml.j2", "address": "web", "port": 80}}}),
        encoding="utf-8")
    return root


def test_bring_up_boots_the_device_beside_the_copy_and_reports_a_failed_install(
    repo: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ostler_stack, "lease_up", lambda *_args, **_kw: QaOutcome(
        True, "stack brought up and healthy at http://localhost:49200",
        {"entry_url": "http://localhost:49200", "address_book": "/copy/addresses.json"}))
    seen: list[object] = []

    def devices(_root: object, *, env: dict[str, str], **_kw: object) -> list[dict[str, object]]:
        seen.append((env["STABLEMATE_LEASE"], Path(env["STABLEMATE_ADDRESS_BOOK"]).name))
        return [{"ready": "no", "failed_step": "install-app", "error": "exit 1: adb: no devices",
                 "source": "app", "manifest": {"stack_file": "services/app/ops/stack.yml"}}]

    monkeypatch.setattr(qa_devices, "bring_up_book_devices", devices)
    status = runner.ensure_stack(LOG, repo_dir=str(repo), lease="story-1")
    assert seen == [("story-1", "addresses.json")]
    assert (status.ready, status.failed_step) == ("no", "install-app")
    assert status.notes == ("Device step `install-app` failed on copy story-1:\nexit 1: adb: no devices\n"
                            "Repair that step under `device:` in `services/app/ops/stack.yml`.")
    monkeypatch.setattr(qa_devices, "bring_up_book_devices", lambda *_a, **_kw: [{"ready": "yes"}])
    assert runner.ensure_stack(LOG, repo_dir=str(repo), lease="story-1").ready == "yes"


def test_bring_up_names_the_phone_plays_drive_and_a_phone_it_could_not_bring_up(
    repo: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ostler_stack, "lease_up", lambda *_args, **_kw: QaOutcome(
        True, "stack brought up and healthy at http://localhost:49200", {"entry_url": "http://localhost:49200"}))
    monkeypatch.setattr(qa_devices, "bring_up_book_devices", lambda *_a, **_kw: [
        {"ready": "yes", "said": "physical android phone R5CT1234", "source": "app"}])
    status = runner.ensure_stack(LOG, repo_dir=str(repo), lease="story-1")
    assert status.ready == "yes"
    assert status.notes.endswith("Plays drive the physical android phone R5CT1234.")
    monkeypatch.setattr(qa_devices, "bring_up_book_devices", lambda *_a, **_kw: [
        {"ready": "no", "failed_step": "phone boot", "error": "no phone is attached",
         "source": "app", "manifest": {"stack_file": "services/app/ops/stack.yml"}}])
    status = runner.ensure_stack(LOG, repo_dir=str(repo), lease="story-1")
    assert status.notes == ("The phone `boot` failed on copy story-1:\nno phone is attached. Attach a phone, "
                            "or repair `phone:` in `services/app/ops/stack.yml`.")


def test_a_device_step_failing_after_compose_names_the_step_its_stderr_and_the_leased_copy(
    repo: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    (repo / "services" / "web" / "ops" / "stack.yml").write_text(yaml.safe_dump({
        "services": {"web": {"about": "the web app", "define": "web.yml.j2", "address": "web", "port": 80}},
        "device": [{"name": "reverse the gateway and proxy ports",
                    "run": "echo 'adb: error: more than one device' >&2; exit 1"}]}), encoding="utf-8")
    monkeypatch.setattr(ostler_stack, "lease_up", lambda *_args, **_kw: QaOutcome(
        True, "stack brought up and healthy at http://localhost:49200", {"entry_url": "http://localhost:49200"}))
    status = runner.ensure_stack(LOG, repo_dir=str(repo), lease="p3f2270db")
    assert status.ready == "no"
    assert "reverse the gateway and proxy ports" in status.notes
    assert "adb: error: more than one device" in status.notes
    assert "p3f2270db" in status.notes
    assert "docker compose could not bring" not in status.notes
