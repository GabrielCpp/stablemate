"""Story-scoped book_check on a real layered book with SOURCES and pre-existing drift."""
from __future__ import annotations

import logging
import shutil
import subprocess
import sys
from pathlib import Path

from workhorse_workflows.coder.qa import nodes as book_nodes

LAYERED_SMALL = Path(__file__).resolve().parents[4] / "ostler" / "tests" / "layered_books" / "small"
SOURCES = """under  app/
core/list_guests.py  app/show.py::show
core/sign_book.py  app/sign.py::sign
entries/anything_else.py  app/usage.py::usage
entries/read.py  app/show.py::show
entries/sign.py  app/sign.py::sign
places/add_line.py  app/store.py::put
places/guest_file.py  app/store.py::ROOT
places/read_lines.py  app/store.py::rows
values/guest.py  app/sign.py::sign
"""


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True)


def _commit(repo: Path, message: str, *paths: str) -> None:
    _git(repo, "add", "--", *paths)
    _git(repo, "commit", "-q", "-m", message)


def _setup_layered_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.com")
    (repo / "agents.yml").write_text("repo:\n  name: small\nbook:\n  home: repo\nservices:\n  small:\n    path: .\n", encoding="utf-8")
    book = repo / "services" / "small"
    shutil.copytree(LAYERED_SMALL, book, ignore=shutil.ignore_patterns("__pycache__"))
    (repo / "services" / "__init__.py").write_text("", encoding="utf-8")
    (book / "captures").mkdir(exist_ok=True)
    for name in ("guests.txt", "none.txt"):
        (book / "captures" / name).write_text("", encoding="utf-8")
    (book / "SOURCES").write_text(SOURCES, encoding="utf-8")
    app_files = {
        "app/sign.py": "from app.store import put\n\ndef sign(name):\n    return put(name.strip())\n",
        "app/show.py": "from app.store import rows\n\ndef show():\n    return rows()\n",
        "app/store.py": "ROOT = 'guests'\n\ndef put(name):\n    return name\n\ndef rows():\n    return []\n",
        "app/usage.py": "def usage():\n    return 'usage'\n",
    }
    for rel, text in app_files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _commit(repo, "chore: initial layered book", "agents.yml", "services", "app")
    subprocess.run([sys.executable, "-m", "ostler.book", "stamp", "services.small", "--app", "."], cwd=repo, check=True, capture_output=True)
    _commit(repo, "chore: stamp layered book", "services/small/SOURCES")
    (repo / "app/usage.py").write_text("def usage():\n    return 'drifted'\n", encoding="utf-8")
    (repo / "app/untracked_module.py").write_text("def orphan():\n    return 1\n", encoding="utf-8")
    _commit(repo, "feat: unrelated prior drift", "app/usage.py", "app/untracked_module.py")
    return repo


def test_book_check_ignores_preexisting_layered_drift_and_catches_story_and_gone_faults(tmp_path: Path) -> None:
    repo = _setup_layered_repo(tmp_path)
    logger = logging.getLogger("test")
    _git(repo, "checkout", "-qb", "story-1")
    (repo / "app/show.py").write_text("from app.store import rows\n\ndef show():\n    return rows()[:5]\n", encoding="utf-8")
    _commit(repo, "feat: trim show\n\nStory: S-1", "app/show.py")

    unread = book_nodes.book_check(logger, "small", repo_dir=str(repo), story="S-1", story_slug="story-1")
    assert unread.exit_code == 1, unread
    assert "app/show.py::show changed" in unread.output, unread.output
    assert "app/usage.py" not in unread.output and "app/untracked_module.py" not in unread.output, unread.output

    subprocess.run([sys.executable, "-m", "ostler.book", "stamp", "services.small", "ListGuests", "Read", "--app", "."], cwd=repo, check=True, capture_output=True)
    clean = book_nodes.book_check(logger, "small", repo_dir=str(repo), story="S-1", story_slug="story-1")
    assert clean.exit_code == 0, clean

    sources_file = repo / "services" / "small" / "SOURCES"
    sources_file.write_text(sources_file.read_text(encoding="utf-8").replace("app/sign.py::sign", "app/sign.py::gone_fn", 1), encoding="utf-8")
    broken = book_nodes.book_check(logger, "small", repo_dir=str(repo), story="S-1", story_slug="story-1")
    assert broken.exit_code == 1, broken
    assert "app/sign.py::gone_fn names no code" in broken.output, broken.output
