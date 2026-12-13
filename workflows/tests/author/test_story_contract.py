from __future__ import annotations

import logging
from pathlib import Path

import pytest
from _books import write_book
from _workspace import lay_out, name_members, run_git
from _epics import story_dir as epic_story_dir
from ostler import Ostler

from workhorse_workflows.author.shared.nodes import stories
from workhorse_workflows.author.shared.nodes.services import service_errors
from workhorse_workflows.author.shared.nodes.stories import validate_story
from workhorse_workflows.author.shared.paths import agents_repo_root
from workhorse_workflows.kit.paths import ostler_for


_ONE_CRITERION = "- The compiler emits a safe AST."


def _authored_story(
    repo: Path,
    technical_notes: str,
    services: tuple[str, ...] = ("api-service",),
    criteria: str = _ONE_CRITERION,
    okf: Ostler | None = None,
) -> str:
    write_book(repo, "api-service")
    okf = okf or Ostler(repo)
    okf.create_epic("parser", "Parser")
    assert okf.create_story("parser", "safe-ast", "Safe AST").ok
    story_dir = str(epic_story_dir("parser", "safe-ast"))
    path = repo / story_dir / "story.md"
    text = path.read_text(encoding="utf-8")
    if services:
        text = text.replace("\n---\n", f"\nservices: [{', '.join(services)}]\n---\n", 1)
    text = text.replace("## Context\n", "## Context\n\nCompile formulas safely.\n")
    text = text.replace(
        "## Acceptance Criteria\n",
        f"## Acceptance Criteria\n\n{criteria}\n",
    )
    text = text.replace("## Technical Notes\n", f"## Technical Notes\n\n{technical_notes}\n")
    path.write_text(text, encoding="utf-8")
    return story_dir


def test_technical_notes_require_a_grounded_code_pointer(
    logger: logging.Logger, repo: Path
) -> None:
    """This fails when prose-only mechanics can masquerade as implementation evidence."""
    story_dir = _authored_story(repo, "The old parser traverses expressions recursively.")

    result = validate_story(logger, story_dir=story_dir, repo_dir=str(repo))

    assert result.ok is False
    assert "path::symbol" in result.errors


def test_technical_notes_accept_an_existing_code_pointer(
    logger: logging.Logger, repo: Path
) -> None:
    """This fails when an exact prior implementation pointer cannot satisfy the contract."""
    source = repo / "legacy" / "parser.py"
    source.parent.mkdir(parents=True)
    source.write_text("def parse_ast():\n    pass\n", encoding="utf-8")
    story_dir = _authored_story(
        repo,
        "- `legacy/parser.py::parse_ast` recursively maps the supported expression nodes.",
    )

    result = validate_story(logger, story_dir=story_dir, repo_dir=str(repo))

    assert result.ok is True, result.errors


def test_technical_notes_reject_a_pointer_outside_the_repository(
    logger: logging.Logger, repo: Path
) -> None:
    """This fails when traversal can masquerade as repository-grounded evidence."""
    outside = repo.parent / "outside.py"
    outside.write_text("def parse_ast():\n    pass\n", encoding="utf-8")
    story_dir = _authored_story(
        repo,
        f"- `../{outside.name}::parse_ast` maps the supported expression nodes.",
    )

    result = validate_story(logger, story_dir=story_dir, repo_dir=str(repo))

    assert result.ok is False
    assert "names no file under the repository" in result.errors


def test_technical_notes_allow_an_explicit_absence_of_prior_implementation(
    logger: logging.Logger, repo: Path
) -> None:
    """This fails when genuinely greenfield work is forced to invent a code pointer."""
    story_dir = _authored_story(repo, "No prior implementation reference exists.")

    result = validate_story(logger, story_dir=story_dir, repo_dir=str(repo))

    assert result.ok is True, result.errors


def test_technical_notes_require_the_exact_greenfield_statement(
    logger: logging.Logger, repo: Path
) -> None:
    """This fails when the exception can be buried in contradictory prose."""
    story_dir = _authored_story(
        repo,
        "No prior implementation reference exists. Maybe there is one in another service.",
    )

    result = validate_story(logger, story_dir=story_dir, repo_dir=str(repo))

    assert result.ok is False
    assert "exact statement" in result.errors
    assert "alone as its whole body" in result.errors


_NOTES = "- `legacy/parser.py::parse_ast` recursively maps the supported expression nodes."


def _with_pointer(repo: Path) -> None:
    source = repo / "legacy" / "parser.py"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("def parse_ast():\n    pass\n", encoding="utf-8")


def test_a_story_that_lists_no_services_fails(logger: logging.Logger, repo: Path) -> None:
    _with_pointer(repo)
    story_dir = _authored_story(repo, _NOTES, services=())

    result = validate_story(logger, story_dir=story_dir, repo_dir=str(repo))

    assert result.ok is False
    assert "services" in result.errors


def test_a_story_that_names_an_unknown_book_fails(logger: logging.Logger, repo: Path) -> None:
    _with_pointer(repo)
    story_dir = _authored_story(repo, _NOTES, services=("ghost-service",))

    result = validate_story(logger, story_dir=story_dir, repo_dir=str(repo))

    assert result.ok is False
    assert "ghost-service" in result.errors


def _web_book(repo: Path) -> None:
    write_book(repo, "web-app", screens=True)


def test_a_story_with_a_ui_service_needs_a_mockup_beside_it(
    logger: logging.Logger, repo: Path
) -> None:
    _with_pointer(repo)
    _web_book(repo)
    story_dir = _authored_story(repo, _NOTES, services=("web-app",))

    missing = validate_story(logger, story_dir=story_dir, repo_dir=str(repo))
    (repo / story_dir / "mockup.html").write_text("<html></html>\n", encoding="utf-8")
    drawn = validate_story(logger, story_dir=story_dir, repo_dir=str(repo))

    assert missing.ok is False
    assert "mockup.html" in missing.errors
    assert drawn.ok is True, drawn.errors


def test_a_todo_written_as_the_products_noun_is_not_an_open_question(
    logger: logging.Logger, repo: Path
) -> None:
    """This fails when a todo app's stories trip the marker check on the word for what they build."""
    _with_pointer(repo)
    notes = f"{_NOTES}\n\nA person adds a Todo, the todo list shows it, and nothing is left to do."
    story_dir = _authored_story(repo, notes)

    result = validate_story(logger, story_dir=story_dir, repo_dir=str(repo))

    assert result.ok is True, result.errors


@pytest.mark.parametrize(
    "line",
    ["TODO pick the retry limit.", "todo: pick the retry limit.", "The retry limit is TBD."],
)
def test_a_marker_in_capitals_or_before_a_colon_is_an_open_question(
    logger: logging.Logger, repo: Path, line: str
) -> None:
    """This fails when narrowing the check to markers lets a real placeholder through."""
    _with_pointer(repo)
    story_dir = _authored_story(repo, f"{_NOTES}\n\n{line}")

    result = validate_story(logger, story_dir=story_dir, repo_dir=str(repo))

    assert result.ok is False
    assert "unresolved decision" in result.errors


def test_in_a_workspace_a_story_naming_an_artifacts_book_is_accepted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    laid = lay_out(tmp_path, run_git)
    name_members(tmp_path, monkeypatch, laid)
    write_book(laid.artifacts, "api/api-service")

    errors = service_errors(Ostler(agents_repo_root(str(laid.api))), "the story", ["api-service"])

    assert errors == []


def test_in_a_workspace_a_book_only_in_a_member_repo_is_no_book(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    laid = lay_out(tmp_path, run_git)
    name_members(tmp_path, monkeypatch, laid)
    write_book(laid.api, "web-app")

    errors = service_errors(Ostler(agents_repo_root(str(laid.api))), "the story", ["web-app"])

    assert len(errors) == 1 and "web-app" in errors[0]


def test_in_a_workspace_a_pointer_names_a_file_of_the_code_repository(
    logger: logging.Logger, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """This fails when a pointer to existing code is looked up in the artifacts folder."""
    laid = lay_out(tmp_path, run_git)
    name_members(tmp_path, monkeypatch, laid)
    source = laid.api / "legacy" / "parser.py"
    source.parent.mkdir(parents=True)
    source.write_text("def parse_ast():\n    pass\n", encoding="utf-8")
    story_dir = _authored_story(
        agents_repo_root(str(laid.api)),
        "- `legacy/parser.py::parse_ast` recursively maps the supported expression nodes.",
        okf=ostler_for(str(laid.api)),
    )

    result = validate_story(logger, story_dir=story_dir, repo_dir=str(laid.api))

    assert "names no file under the repository" not in result.errors


def _criteria(count: int) -> str:
    return "\n".join(f"- The compiler handles case {n}." for n in range(count))


def test_a_story_holds_at_most_seven_acceptance_criteria(
    logger: logging.Logger, repo: Path
) -> None:
    """This fails when a story that needs eight lines is not told to split."""
    _with_pointer(repo)
    story_dir = _authored_story(repo, _NOTES, criteria=_criteria(8))

    result = validate_story(logger, story_dir=story_dir, repo_dir=str(repo))

    assert result.ok is False
    assert "holds 8 lines; a story holds one to seven" in result.errors


def test_a_story_holds_seven_acceptance_criteria(logger: logging.Logger, repo: Path) -> None:
    """This fails when the ceiling refuses the seventh line."""
    _with_pointer(repo)
    story_dir = _authored_story(repo, _NOTES, criteria=_criteria(7))

    result = validate_story(logger, story_dir=story_dir, repo_dir=str(repo))

    assert result.ok is True, result.errors


def test_a_story_with_no_acceptance_criterion_list_is_refused(
    logger: logging.Logger, repo: Path
) -> None:
    """This fails when prose with no list item passes as acceptance criteria."""
    _with_pointer(repo)
    story_dir = _authored_story(repo, _NOTES, criteria="The compiler emits a safe AST.")

    result = validate_story(logger, story_dir=story_dir, repo_dir=str(repo))

    assert result.ok is False
    assert "holds 0 lines" in result.errors


_PLACED = "src/shop/orders/pricer.py"


def _place(monkeypatch: pytest.MonkeyPatch, paths: list[str]) -> None:
    rows = [{"page": "systems/shop/orders/pricer.md", "title": "Pricer", "paths": paths}]
    monkeypatch.setattr(stories, "placed_pages", lambda *_args: rows)


def test_a_technical_note_may_name_a_path_the_linked_design_places(
    logger: logging.Logger, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """This fails when a story for new code must invent an existing file to point at."""
    _place(monkeypatch, [_PLACED])
    story_dir = _authored_story(repo, f"- `{_PLACED}` is where the design puts the pricer.")

    result = validate_story(logger, story_dir=story_dir, repo_dir=str(repo), milestone_dir="m")

    assert result.ok is True, result.errors


def test_a_symbol_pointer_to_a_placed_path_needs_no_file(
    logger: logging.Logger, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """This fails when a placed path with a symbol is refused for a file the story creates."""
    _place(monkeypatch, [_PLACED])
    story_dir = _authored_story(repo, f"- `{_PLACED}::price` is the entry point.")

    result = validate_story(logger, story_dir=story_dir, repo_dir=str(repo), milestone_dir="m")

    assert result.ok is True, result.errors


def test_a_path_no_linked_design_places_is_refused(
    logger: logging.Logger, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """This fails when any path in backticks passes as a pointer."""
    _place(monkeypatch, [])
    story_dir = _authored_story(repo, f"- `{_PLACED}` is where the design puts the pricer.")

    result = validate_story(logger, story_dir=story_dir, repo_dir=str(repo), milestone_dir="m")

    assert result.ok is False
    assert "placed path" in result.errors
