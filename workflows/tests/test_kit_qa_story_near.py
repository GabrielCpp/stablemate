"""Tests for which stack book folder kit.qa.runner.story_near picks across repositories."""
from __future__ import annotations

from pathlib import Path

import pytest

from workhorse._vendor.stablemate_core import config

from workhorse_workflows.kit.qa import runner
from _workspace import write_book


def test_a_story_across_two_repos_picks_the_stack_that_reaches_the_other(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(config.ARTIFACTS_DIR_ENV, str(tmp_path))
    write_book(tmp_path, "acme")
    write_book(tmp_path, "acme/alert")
    write_book(tmp_path, "acme/mobile-gateway")
    write_book(tmp_path, "globex/mobile", reaches=["acme"])

    picked = runner.story_near(tmp_path, ["alert", "mobile-gateway", "mobile"], "services")

    assert picked == str(tmp_path / "services" / "globex" / "mobile")


def test_a_reach_into_one_service_of_a_book_covers_no_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(config.ARTIFACTS_DIR_ENV, str(tmp_path))
    write_book(tmp_path, "acme")
    write_book(tmp_path, "acme/alert")
    write_book(tmp_path, "globex/mobile", reaches=["acme:alert"])

    assert runner.story_near(tmp_path, ["alert", "mobile"], "services") == ""


def test_two_stacks_that_cover_nothing_of_each_other_pick_no_book(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(config.ARTIFACTS_DIR_ENV, str(tmp_path))
    write_book(tmp_path, "acme/alert")
    write_book(tmp_path, "globex/mobile")

    assert runner.story_near(tmp_path, ["alert", "mobile"], "services") == ""


def test_two_stacks_that_reach_each_other_pick_no_book(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(config.ARTIFACTS_DIR_ENV, str(tmp_path))
    write_book(tmp_path, "acme/alert", reaches=["mobile"])
    write_book(tmp_path, "globex/mobile", reaches=["alert"])

    assert runner.story_near(tmp_path, ["alert", "mobile"], "services") == ""
