"""`read_request`: the request, the decisions that serve it and the tradeoffs a milestone accepts."""
from __future__ import annotations

import logging
from pathlib import Path

import pytest
from _milestones import write_milestone
from workhorse._vendor.stablemate_core.config import ConfigError

from workhorse_workflows.author.request.request import read_request, request_text, select_milestone


def _folder(repo: Path) -> str:
    return str(write_milestone(repo).parent)


def test_the_request_holds_lines_decisions_and_tradeoffs(repo: Path, logger: logging.Logger) -> None:
    request = read_request(logger, _folder(repo))
    assert [(line.id, line.text) for line in request.lines] == [
        ("R1", "An account holder signs in."),
        ("R2", "An account holder recovers access."),
    ]
    assert [(d.id, d.lines) for d in request.decisions] == [("D1", ["R1", "R2"])]
    assert request.decisions[0].text == "Firebase owns authentication."
    assert request.tradeoffs == ["Profile editing is excluded."]


def _rewrite(milestone: Path, old: str, new: str) -> str:
    text = milestone.read_text(encoding="utf-8")
    assert old in text
    milestone.write_text(text.replace(old, new), encoding="utf-8")
    return str(milestone.parent)


def test_an_outcome_without_numbered_lines_is_refused(repo: Path, logger: logging.Logger) -> None:
    milestone = write_milestone(repo)
    folder = _rewrite(milestone, "- R1. An account holder signs in.\n- R2. An account holder recovers access.\n", "")
    with pytest.raises(ConfigError, match="no numbered outcome"):
        read_request(logger, folder)


def test_an_outcome_wrapped_on_two_lines_is_read_whole(repo: Path, logger: logging.Logger) -> None:
    folder = _rewrite(write_milestone(repo), "An account holder signs in.", "An account holder\n  signs in.")
    assert read_request(logger, folder).lines[0].text == "An account holder signs in."


def test_an_outcome_written_as_a_quote_is_still_read(repo: Path, logger: logging.Logger) -> None:
    folder = _rewrite(write_milestone(repo), "- R", "> R")
    assert [line.id for line in read_request(logger, folder).lines] == ["R1", "R2"]


@pytest.mark.parametrize(
    ("decision", "message"),
    [
        ("- **D1.** Firebase owns authentication.", "decision D1 names no request line"),
        ("- **D1 (R9).** Firebase owns authentication.", "decision D1 names R9"),
        ("- **Firebase.** Firebase owns authentication.", "decision 'Firebase"),
    ],
)
def test_a_decision_that_names_no_real_line_is_refused(
    repo: Path, logger: logging.Logger, decision: str, message: str
) -> None:
    milestone = write_milestone(repo)
    folder = _rewrite(milestone, "- **D1 (R1, R2).** Firebase owns authentication.", decision)
    with pytest.raises(ConfigError, match=message):
        read_request(logger, folder)


def test_the_approved_milestone_is_found(repo: Path, logger: logging.Logger) -> None:
    milestone = write_milestone(repo)
    found = select_milestone(logger, repo_dir=str(repo))
    assert found.name == "account-access"
    assert found.folder == str(milestone.parent)


def test_no_approved_milestone_is_refused(repo: Path, logger: logging.Logger) -> None:
    write_milestone(repo, status="proposed")
    with pytest.raises(ConfigError, match="found no milestone to write"):
        select_milestone(logger, repo_dir=str(repo))


def test_two_approved_milestones_are_refused(repo: Path, logger: logging.Logger) -> None:
    write_milestone(repo)
    write_milestone(repo, "second")
    with pytest.raises(ConfigError, match="found no milestone to write"):
        select_milestone(logger, repo_dir=str(repo))


def test_an_ostler_error_on_the_milestone_is_refused(repo: Path, logger: logging.Logger) -> None:
    milestone = write_milestone(repo)
    _rewrite(milestone, "## Acceptance\n\nSign-in and recovery pass end to end.\n\n", "")
    with pytest.raises(ConfigError, match="ostler reports errors"):
        select_milestone(logger, repo_dir=str(repo))


def _area(milestone: Path, name: str, decision: str) -> None:
    page = milestone.parent / "areas" / name / "area.md"
    page.parent.mkdir(parents=True)
    page.write_text(f"# The {name} area\n\n## Architecture Decisions\n\n{decision}\n", encoding="utf-8")


def test_the_decisions_of_each_area_join_the_request(repo: Path, logger: logging.Logger) -> None:
    milestone = write_milestone(repo)
    _area(milestone, "recovery", "- D2 (R2). A code is sent\n  by mail.")
    request = read_request(logger, str(milestone.parent))
    assert [(d.id, d.text) for d in request.decisions] == [
        ("D1", "Firebase owns authentication."), ("D2", "A code is sent by mail."),
    ]


def test_a_decision_number_used_by_two_areas_is_refused(repo: Path, logger: logging.Logger) -> None:
    milestone = write_milestone(repo)
    _area(milestone, "recovery", "- D1 (R2). A code is sent by mail.")
    with pytest.raises(ConfigError, match="decision D1 is written twice"):
        read_request(logger, str(milestone.parent))


def test_the_tradeoffs_leave_out_the_paragraph_that_opens_them(repo: Path, logger: logging.Logger) -> None:
    folder = _rewrite(write_milestone(repo), "Profile editing is excluded.", "The release leaves these out.\n\n- Profile editing.")
    assert read_request(logger, folder).tradeoffs == ["Profile editing."]


def test_the_named_one_of_two_approved_milestones_is_found(repo: Path, logger: logging.Logger) -> None:
    write_milestone(repo)
    write_milestone(repo, "second")
    assert select_milestone(logger, "second", str(repo)).name == "second"


def test_every_prompt_of_a_technical_milestone_is_told_so(repo: Path, logger: logging.Logger) -> None:
    milestone = write_milestone(repo)
    feature = request_text(read_request(logger, str(milestone.parent)))
    folder = _rewrite(milestone, "status: approved", "status: approved\nkind: technical")
    technical = request_text(read_request(logger, folder), ["R1"])
    assert "nothing a person sees" not in feature
    assert "nothing a person sees" in technical
