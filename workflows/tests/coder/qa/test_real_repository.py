"""The touched-books lane against a real git repository, with the real `ostler book` commands."""
from __future__ import annotations

import logging
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from workhorse_workflows.coder.qa import nodes as book_nodes
from workhorse_workflows.coder.qa.value import BookPlay

SERVICE = """from ostler.book import App, Screen, Service

{screens}
service = Service(
    name="{title}",
    new_model=lambda today: None,
    surface=lambda env: None,
    journeys=(),
    stack=lambda log: None,
    screens=({names}),
    app=App(roots=("src/{name}",), verified="VERIFIED", ignore=()),
)
"""

SCREEN = """class {cls}(Screen):
    source = ("src/{name}/{file}.py",)

"""

Git = Callable[..., subprocess.CompletedProcess[str]]


def _write(root: Path, rel: str, text: str) -> None:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def _book(root: Path, name: str, files: tuple[str, ...], title: str = "") -> None:
    classes = [file.capitalize() for file in files]
    screens = "".join(SCREEN.format(cls=cls, name=name, file=file) for cls, file in zip(classes, files, strict=True))
    _write(root, f"services/{name}/__init__.py", "")
    _write(root, f"services/{name}/service.py", SERVICE.format(name=name, title=title or name, screens=screens, names="".join(f"{cls}, " for cls in classes)))
    for file in files:
        _write(root, f"src/{name}/{file}.py", "one\n")


def _head(git: Git, root: Path) -> str:
    return git(root, "rev-parse", "HEAD").stdout.strip()


def _commit(git: Git, root: Path, message: str, *paths: str) -> None:
    git(root, "add", *paths)
    git(root, "commit", "-qm", message, "--", *paths)


def _verified(root: Path, name: str) -> str:
    return (root / "services" / name / "VERIFIED").read_text(encoding="utf-8").strip()


@pytest.fixture
def books(repo: Path, git: Git) -> Path:
    """Three books verified at the first commit, then an older commit that moved `c` with no story behind it."""
    _write(repo, "services/__init__.py", "")
    _book(repo, "a", ("home",))
    _book(repo, "b", ("page",))
    _book(repo, "c", ("old", "new"))
    _commit(git, repo, "chore: add the books", "services", "src")
    first = _head(git, repo)
    for name in ("a", "b", "c"):
        _write(repo, f"services/{name}/VERIFIED", first + "\n")
    _commit(git, repo, "chore: verify the books", "services")
    _write(repo, "src/c/old.py", "two\n")
    _commit(git, repo, "fix: change c on its own", "src/c/old.py")
    _write(repo, "src/b/page.py", "two\n")
    _commit(git, repo, "feat: change b for the story\n\nStory: S-1", "src/b/page.py")
    return repo


def test_a_story_that_declares_one_service_covers_it_and_the_book_its_commits_touched(
    books: Path, logger: logging.Logger
) -> None:
    covered = book_nodes.covered_services(logger, ["a"], repo_dir=str(books), story_slug="s-1", story_id="S-1")

    assert covered.services == ["a", "b"], covered


def test_a_book_current_at_the_story_base_is_stamped_and_a_current_book_is_left_alone(
    books: Path, git: Git, logger: logging.Logger
) -> None:
    first = _verified(books, "a")

    played = book_nodes.stamp_books_verified(logger, ["a", "b"], story_slug="s-1", story_id="S-1", repo_dir=str(books))

    assert played.exit_code == 0, played
    assert _head(git, books).startswith(_verified(books, "b"))
    assert _verified(books, "a") == first


def test_a_second_visit_after_a_commit_that_changes_no_app_source_stamps_nothing(
    books: Path, git: Git, logger: logging.Logger
) -> None:
    book_nodes.stamp_books_verified(logger, ["b"], story_slug="s-1", story_id="S-1", repo_dir=str(books))
    stamped = _verified(books, "b")
    _write(books, "README.md", "# changed\n")
    _commit(git, books, "docs: reword the readme", "README.md")

    book_nodes.stamp_books_verified(logger, ["b"], story_slug="s-1", story_id="S-1", repo_dir=str(books))

    assert _verified(books, "b") == stamped
    assert not _head(git, books).startswith(stamped)


def test_a_book_the_story_did_not_touch_is_not_covered(books: Path, logger: logging.Logger) -> None:
    covered = book_nodes.covered_services(logger, ["a"], repo_dir=str(books), story_slug="s-1", story_id="S-1")

    assert "c" not in covered.services, covered


def test_a_book_behind_before_the_story_is_covered_when_the_story_touches_it_and_never_stamped(
    books: Path, git: Git, logger: logging.Logger
) -> None:
    first = _verified(books, "c")
    _write(books, "src/c/new.py", "two\n")
    _commit(git, books, "feat: change c for the second story\n\nStory: S-2", "src/c/new.py")

    covered = book_nodes.covered_services(logger, ["a"], repo_dir=str(books), story_slug="s-2", story_id="S-2")
    played = book_nodes.stamp_books_verified(logger, covered.services, story_slug="s-2", story_id="S-2", repo_dir=str(books))

    assert covered.services == ["a", "c"], covered
    assert played.exit_code == 0, played
    assert _verified(books, "c") == first


def test_the_selection_runs_for_real_over_the_story_diff(books: Path, logger: logging.Logger, tmp_path: Path) -> None:
    plan = book_nodes.book_plan(logger, "b", str(tmp_path / "spec"), story_slug="s-1", story_id="S-1", repo_dir=str(books))

    assert plan.exit_code == 0, plan.output
    assert plan.service == "b" and plan.uncovered == [], plan
    assert plan.changed == 1, plan
    assert (tmp_path / "spec" / "qa" / "book" / "b-affected.json").is_file()


def test_the_selection_reads_the_report_of_a_book_named_apart_from_its_folder(
    books: Path, git: Git, logger: logging.Logger, tmp_path: Path
) -> None:
    _book(books, "d", ("page",), title="repo-d")
    _commit(git, books, "chore: add d", "services/d", "src/d")
    _write(books, "services/d/VERIFIED", _head(git, books) + "\n")
    _commit(git, books, "chore: verify d", "services/d")
    _write(books, "src/d/page.py", "two\n")
    _commit(git, books, "feat: change d for the story\n\nStory: S-3", "src/d/page.py")

    plan = book_nodes.book_plan(logger, "d", str(tmp_path / "spec"), story_slug="s-3", story_id="S-3", repo_dir=str(books))

    assert plan.exit_code == 0, plan.output
    assert plan.plan != "none" and plan.changed == 1, plan


def test_on_a_shared_trunk_a_foreign_commits_unnamed_file_leaves_the_stamp_and_sends_no_refusal(
    books: Path, git: Git, logger: logging.Logger
) -> None:
    before = _verified(books, "b")
    _write(books, "src/b/extra.py", "x\n")
    _commit(git, books, "feat: other\n\nStory: S-9", "src/b/extra.py")

    played = book_nodes.stamp_books_verified(logger, ["b"], story_slug="s-1", story_id="S-1", repo_dir=str(books))

    assert played.exit_code == 0, played
    assert _verified(books, "b") == before


def _read(root: Path, name: str, *how: str) -> None:
    subprocess.run([sys.executable, "-m", "ostler.book", "stamp", f"services.{name}", *how, "--app", str(root)], cwd=root, check=False, capture_output=True)


def _audited(git: Git, root: Path, name: str, commit: str) -> None:
    head = _head(git, root)
    git(root, "checkout", "-q", commit)
    _read(root, name, "--audited")
    git(root, "checkout", "-q", "-")
    assert _head(git, root) == head


def test_a_stamped_book_passes_only_once_the_claims_the_story_changed_are_read(books: Path, git: Git, logger: logging.Logger) -> None:
    _audited(git, books, "b", _verified(books, "b"))

    def stamp() -> BookPlay:
        return book_nodes.stamp_books_verified(logger, ["b"], story_slug="s-1", story_id="S-1", repo_dir=str(books))

    unread = stamp()
    assert unread.exit_code == 1 and "read these claims" in unread.output and "Page" in unread.output, unread

    _read(books, "b", "Page")
    read = stamp()
    assert read.exit_code == 0, read
    assert _head(git, books).startswith(_verified(books, "b"))


def test_a_stamped_book_behind_before_the_story_asks_only_for_the_claims_the_story_changed(books: Path, git: Git, logger: logging.Logger) -> None:
    first = _verified(books, "c")
    _audited(git, books, "c", first)
    _write(books, "src/c/new.py", "two\n")
    _commit(git, books, "feat: change c for the second story\n\nStory: S-2", "src/c/new.py")

    def stamp() -> BookPlay:
        return book_nodes.stamp_books_verified(logger, ["c"], story_slug="s-2", story_id="S-2", repo_dir=str(books))

    unread = stamp()
    assert unread.exit_code == 1 and "New" in unread.output and "Old" not in unread.output, unread

    _read(books, "c", "New")
    assert stamp().exit_code == 0
    assert _verified(books, "c") == first


def test_a_stamped_book_the_story_did_not_touch_is_left_alone(books: Path, git: Git, logger: logging.Logger) -> None:
    first = _verified(books, "a")
    _audited(git, books, "a", first)

    assert book_nodes.stamp_books_verified(logger, ["a"], story_slug="s-1", story_id="S-1", repo_dir=str(books)).exit_code == 0
    assert _verified(books, "a") == first


def test_the_storys_own_unnamed_file_is_still_refused(books: Path, git: Git, logger: logging.Logger) -> None:
    _write(books, "src/b/extra.py", "x\n")
    _commit(git, books, "feat: more of the story\n\nStory: S-1", "src/b/extra.py")

    played = book_nodes.stamp_books_verified(logger, ["b"], story_slug="s-1", story_id="S-1", repo_dir=str(books))

    assert played.exit_code == 1, played
    assert "not verified" in played.output


def test_a_foreign_commit_after_the_story_does_not_widen_the_covered_books(
    books: Path, git: Git, logger: logging.Logger
) -> None:
    _write(books, "src/c/new.py", "two\n")
    _commit(git, books, "feat: change c for another story\n\nStory: S-9", "src/c/new.py")

    covered = book_nodes.covered_services(logger, ["a"], repo_dir=str(books), story_slug="s-1", story_id="S-1")

    assert covered.services == ["a", "b"], covered


NEW_FORM = """from ostler.book import Entry, Service

service = Service("n", format=1, about="Notes.", app="src/n", entries=(Entry("api", "http", address="n"),))
"""

NEW_FORM_ENDPOINT = """from ostler.book import Answer, Endpoint


class ListNotes(Endpoint):
    '''Lists notes.'''

    route = "GET /notes"
    source = "src/n/notes.py::list_notes"

    def result():
        return Answer(200, "ok", name="Ok")
"""


def _changed_new_form_book(repo: Path, git: Git) -> None:
    _write(repo, "services/__init__.py", "")
    _write(repo, "services/acme/__init__.py", "")
    _write(repo, "services/acme/n/__init__.py", "")
    _write(repo, "services/acme/stack/stack.yml", "services:\n  n:\n    about: the service itself\n    address: n\n")
    _write(repo, "services/acme/n/service.py", NEW_FORM)
    _write(repo, "services/acme/n/notes.py", NEW_FORM_ENDPOINT)
    _write(repo, "src/n/notes.py", "def list_notes():\n    return []\n")
    _commit(git, repo, "chore: add the book", "services", "src")
    subprocess.run([sys.executable, "-m", "ostler.book", "stamp", "services.acme.n", "--app", ".", "--audited"], cwd=repo, check=True, capture_output=True)
    _commit(git, repo, "chore: stamp the book", "services")
    _write(repo, "src/n/notes.py", "def list_notes():\n    return [1]\n")
    _commit(git, repo, "feat: change n for the story\n\nStory: S-1", "src/n/notes.py")


def test_a_story_that_names_no_service_covers_the_new_form_book_its_commits_touched(
    repo: Path, git: Git, logger: logging.Logger
) -> None:
    _changed_new_form_book(repo, git)

    covered = book_nodes.covered_services(logger, [], repo_dir=str(repo), story_slug="s-1", story_id="S-1")

    assert covered.services == ["acme"], covered


def test_the_check_before_the_play_refuses_while_a_claim_the_story_changed_is_unread(
    repo: Path, git: Git, logger: logging.Logger
) -> None:
    _changed_new_form_book(repo, git)

    unread = book_nodes.book_check(logger, "acme", repo_dir=str(repo), story="S-1")
    assert unread.exit_code == 1 and "still lists claims to read" in unread.output and "ListNotes" in unread.output, unread
    assert book_nodes.book_check(logger, "acme", repo_dir=str(repo)).exit_code == 0

    subprocess.run([sys.executable, "-m", "ostler.book", "stamp", "services.acme.n", "ListNotes", "--app", "."], cwd=repo, check=True, capture_output=True)
    read = book_nodes.book_check(logger, "acme", repo_dir=str(repo), story="S-1")
    assert read.exit_code == 0, read


OUTSIDE = """from ostler.book import Documentation, Environment, Screen, Service, State


class Home(Screen):
    first = True
    source = ("https://vendor.example.com/docs/home",)


service = Service(
    name="vendor",
    standalone="a vendor system no book of this product calls",
    new_model=State,
    surface=lambda env: None,
    journeys=(),
    stack=lambda log: None,
    screens=(Home,),
    languages=("en",),
    environments={"live": Environment(name="live", hosts={})},
    default_environment="live",
    documentation=Documentation(sites=("https://vendor.example.com/docs",)),
)
"""


def test_a_book_of_an_outside_system_is_never_touched_stamped_or_refused(
    books: Path, git: Git, logger: logging.Logger, caplog: pytest.LogCaptureFixture
) -> None:
    _write(books, "services/vendor/__init__.py", "")
    _write(books, "services/vendor/service.py", OUTSIDE)
    subprocess.run([sys.executable, "-m", "ostler.book", "index", "services.vendor"], cwd=books, check=True, capture_output=True)
    _commit(git, books, "docs: add the book of the vendor\n\nStory: S-1", "services/vendor")

    covered = book_nodes.covered_services(logger, ["a"], repo_dir=str(books), story_slug="s-1", story_id="S-1")
    with caplog.at_level(logging.INFO, logger=logger.name):
        played = book_nodes.stamp_books_verified(logger, ["vendor"], story_slug="s-1", story_id="S-1", repo_dir=str(books))
    checked = book_nodes.book_check(logger, "vendor", repo_dir=str(books))

    assert "vendor" not in covered.services, covered
    assert played.exit_code == 0, played
    assert not (books / "services" / "vendor" / "VERIFIED").exists()
    assert checked.exit_code == 0, checked
    assert "the book of services.vendor describes an outside system, nothing to stamp" in caplog.text, caplog.text


def test_a_book_of_an_outside_system_selects_no_play_and_is_not_a_usage_error(
    books: Path, git: Git, logger: logging.Logger, tmp_path: Path
) -> None:
    _write(books, "services/vendor/__init__.py", "")
    _write(books, "services/vendor/service.py", OUTSIDE)
    subprocess.run([sys.executable, "-m", "ostler.book", "index", "services.vendor"], cwd=books, check=True, capture_output=True)
    _commit(git, books, "docs: add the book of the vendor\n\nStory: S-1", "services/vendor")

    plan = book_nodes.book_plan(logger, "vendor", str(tmp_path / "spec"), story_slug="s-1", story_id="S-1", repo_dir=str(books))

    assert plan.exit_code == 0, plan
    assert plan.plan == "none", plan
    assert not plan.only and not plan.by_journey and not plan.uncovered, plan
    assert "services.vendor describes an outside system" in plan.reason, plan


def test_book_check_catches_stale_claims_via_since_base_without_story_trailer(
    repo: Path, git: Git, logger: logging.Logger
) -> None:
    _write(repo, "services/__init__.py", "")
    _write(repo, "services/acme/__init__.py", "")
    _write(repo, "services/acme/n/__init__.py", "")
    _write(repo, "services/acme/stack/stack.yml", "services:\n  n:\n    about: the service itself\n    address: n\n")
    _write(repo, "services/acme/n/service.py", NEW_FORM)
    _write(repo, "services/acme/n/notes.py", NEW_FORM_ENDPOINT)
    _write(repo, "src/n/notes.py", "def list_notes():\n    return []\n")
    _commit(git, repo, "chore: add the book", "services", "src")
    subprocess.run([sys.executable, "-m", "ostler.book", "stamp", "services.acme.n", "--app", ".", "--audited"], cwd=repo, check=True, capture_output=True)
    _commit(git, repo, "chore: stamp the book", "services")
    git(repo, "checkout", "-qb", "story-no-trailer")
    _write(repo, "src/n/notes.py", "def list_notes():\n    return [2]\n")
    _commit(git, repo, "feat: change n without trailer", "src/n/notes.py")

    unread = book_nodes.book_check(logger, "acme", repo_dir=str(repo), story="S-1", story_slug="s-1")
    assert unread.exit_code == 1, unread
    assert "--since" in unread.output and "still lists claims to read" in unread.output and "ListNotes" in unread.output, unread

    subprocess.run([sys.executable, "-m", "ostler.book", "stamp", "services.acme.n", "ListNotes", "--app", "."], cwd=repo, check=True, capture_output=True)
    read = book_nodes.book_check(logger, "acme", repo_dir=str(repo), story="S-1", story_slug="s-1")
    assert read.exit_code == 0, read


def test_book_check_checks_layered_sources_book_with_story_and_since(
    repo: Path, git: Git, logger: logging.Logger
) -> None:
    _changed_new_form_book(repo, git)
    (repo / "services" / "acme" / "n" / "STAMPS").unlink()
    _write(repo, "services/acme/n/service.py", "from ostler.words import *\n")
    _write(repo, "services/acme/n/SOURCES", "notes.py  src/n/notes.py::list_notes  deadbeef\n")
    _commit(git, repo, "chore: switch to layered book", "services")
    asked: list[list[str]] = []

    def ask(argv: list[str], cwd: Path) -> BookPlay:
        asked.append(argv)
        if "stale" in argv:
            return BookPlay(exit_code=1, output="services.acme.n: notes.py changed\nservices.acme.n: 1 to fix\n")
        return BookPlay(exit_code=0, output="")

    unread_story = book_nodes.book_check(logger, "acme", repo_dir=str(repo), story="S-1", story_slug="s-1", ask=ask)
    assert unread_story.exit_code == 1, unread_story
    assert "--story" in unread_story.output and "still lists claims to read" in unread_story.output, unread_story
    assert any("stale" in argv and "--story" in argv for argv in asked), asked

    git(repo, "checkout", "-qb", "story-layered-no-trailer")
    _write(repo, "src/n/notes.py", "def list_notes():\n    return [3]\n")
    _commit(git, repo, "feat: change n without trailer", "src/n/notes.py")
    asked.clear()

    unread_since = book_nodes.book_check(logger, "acme", repo_dir=str(repo), story="S-2", story_slug="s-2", ask=ask)
    assert unread_since.exit_code == 1, unread_since
    assert "--since" in unread_since.output and "still lists claims to read" in unread_since.output, unread_since
    assert any("stale" in argv and "--since" in argv for argv in asked), asked


def test_book_check_fails_on_non_stale_exit_code_from_since(
    repo: Path, git: Git, logger: logging.Logger
) -> None:
    _changed_new_form_book(repo, git)
    git(repo, "checkout", "-qb", "story-stale-error")
    _write(repo, "src/n/notes.py", "def list_notes():\n    return [4]\n")
    _commit(git, repo, "feat: change n without trailer", "src/n/notes.py")

    def ask(argv: list[str], cwd: Path) -> BookPlay:
        if "stale" in argv:
            return BookPlay(exit_code=2, output="error: bad base\n")
        return BookPlay(exit_code=0, output="")

    failed = book_nodes.book_check(logger, "acme", repo_dir=str(repo), story="S-2", story_slug="s-2", ask=ask)

    assert failed.exit_code == 2, failed
    assert "--since" in failed.output and "exited 2" in failed.output and "error: bad base" in failed.output, failed
