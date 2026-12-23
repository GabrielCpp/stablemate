"""A build that answers a failure reasons its fix down to the cause before it changes code."""
from __future__ import annotations

from pathlib import Path

import pytest

from workhorse.templates import render

from workhorse_workflows import coder

ORDER = "load /root-cause"


def _prompt(name: str, args: dict[str, str], repo: Path) -> str:
    text = render(f"dev/prompts/{name}.md", {"_node_cwd": str(repo), **args}, Path(coder.__file__).parent)
    return " ".join(text.split())


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("AGENT_CLI", "claude")
    root = tmp_path / "repo"
    (root / ".git").mkdir(parents=True)
    return root


@pytest.fixture
def skilled(repo: Path) -> Path:
    skill = repo / ".claude/skills/root-cause/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: root-cause\ndescription: Judge a fix.\n---\n", encoding="utf-8")
    return repo


@pytest.mark.parametrize(
    ("prompt", "args"),
    [
        ("dev-build", {"cases": "- the total is wrong"}),
        ("dev-build", {"report": "make lint failed"}),
        ("dev-follow-up", {"phase": "build", "report": "make lint failed"}),
    ],
)
def test_a_build_sent_back_reasons_to_the_cause_first(skilled: Path, prompt: str, args: dict[str, str]) -> None:
    text = _prompt(prompt, args, skilled)

    assert text.count(ORDER) == 1
    assert "The cases still bound what you build" in text


@pytest.mark.parametrize(("prompt", "args"), [("dev-build", {}), ("dev-follow-up", {"phase": "build"})])
def test_a_build_with_nothing_red_pays_for_no_chain(skilled: Path, prompt: str, args: dict[str, str]) -> None:
    assert ORDER not in _prompt(prompt, args, skilled)


def test_a_machine_without_the_skill_is_not_sent_to_it(repo: Path) -> None:
    assert ORDER not in _prompt("dev-build", {"report": "make lint failed"}, repo)
