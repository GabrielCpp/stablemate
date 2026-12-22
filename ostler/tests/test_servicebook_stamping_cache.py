"""Tests for per-run caching and ignore-pattern filtering in Format 1 stamping."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from servicebook_desk import alone

from ostler.servicebook import stamp_cache
from ostler.servicebook.loading import Library
from ostler.servicebook.stamping import StampCache, code_of, marks_now_full, stale, stamp, verified


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


def _init_git(repo: Path, files: dict[str, str], msg: str = "init") -> str:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "dev@example.com")
    _git(repo, "config", "user.name", "Dev")
    for rel, body in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", msg)
    return _git(repo, "rev-parse", "HEAD").strip()


def _write(root: Path, files: dict[str, str]) -> Path:
    for rel, body in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return root


def _make_upstream_workspace(tmp_path: Path) -> tuple[Path, Path]:
    app = tmp_path / "code_cache"
    _init_git(app, {
        "api/items.py": (
            "def first_op():\n    return 1\n\n"
            "def second_op():\n    return 2\n\n"
            "def third_op():\n    return 3\n"
        ),
        "web/page.py": "def load_one():\n    return 1\n\ndef load_two():\n    return 2\n",
        "legacy/old.py": "def obsolete():\n    return 0\n",
        "legacy/referenced.py": "def still_called():\n    return 42\n",
    })
    root = _write(tmp_path / "artifacts", {
        "services/acme_cache/shared/__init__.py": "format = 1\n",
        "services/acme_cache/api/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('api', format=1, about='API.', app='api', ignore=('legacy/*',), "
            "entries=(Entry('api', 'http', address='api'),))\n"
        ),
        "services/acme_cache/api/items.py": (
            "from ostler.book import Action, Answer, Endpoint, From, Gives, Nothing\n"
            "class FirstAction(Action):\n"
            "    '''First.'''\n"
            "    def result():\n"
            "        return (Gives('ok'), Nothing('read'))\n"
            "class FirstOp(Endpoint):\n"
            "    '''First op.'''\n"
            "    method, path, source = 'GET', '/first', 'api/items.py::first_op'\n"
            "    action = From(FirstAction)\n"
            "    def result(action):\n"
            "        return Answer(200, 'ok')\n"
            "class SecondOp(Endpoint):\n"
            "    '''Second op.'''\n"
            "    method, path, source = 'GET', '/second', 'api/items.py::second_op'\n"
            "    action = From(FirstAction)\n"
            "    def result(action):\n"
            "        return Answer(200, 'ok')\n"
            "class ThirdOp(Endpoint):\n"
            "    '''Third op.'''\n"
            "    method, path, source = 'GET', '/third', 'api/items.py::third_op'\n"
            "    action = From(FirstAction)\n"
            "    def result(action):\n"
            "        return Answer(200, 'ok')\n"
        ),
        "services/acme_cache/web/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('web', format=1, about='Web.', app='web', ignore=('legacy/*',), "
            "entries=(Entry('web', 'http', address='web'),))\n"
        ),
        "services/acme_cache/web/pages.py": (
            "from ostler.book import Action, Answer, Endpoint, From, Gives, Nothing\n"
            "from services.acme_cache.api.items import FirstOp, SecondOp, ThirdOp\n"
            "class PageAction(Action):\n"
            "    '''Loads page.'''\n"
            "    first = From(FirstOp)\n"
            "    second = From(SecondOp)\n"
            "    third = From(ThirdOp)\n"
            "    def result(first, second, third):\n"
            "        return (Gives('ok'), Nothing('read'))\n"
            "class PageOne(Endpoint):\n"
            "    '''Page one.'''\n"
            "    method, path, source = 'GET', '/one', ('web/page.py::load_one', 'legacy/referenced.py::still_called')\n"
            "    action = From(PageAction)\n"
            "    def result(action):\n"
            "        return Answer(200, 'ok')\n"
            "class PageTwo(Endpoint):\n"
            "    '''Page two.'''\n"
            "    method, path, source = 'GET', '/two', 'web/page.py::load_two'\n"
            "    first = From(FirstOp)\n"
            "    second = From(SecondOp)\n"
            "    third = From(ThirdOp)\n"
            "    def result(first, second, third):\n"
            "        return Answer(200, 'ok')\n"
        ),
    })
    return root, app


def test_stamping_caches_upstream_codereach_and_respects_ignore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, app = _make_upstream_workspace(tmp_path)
    with alone():
        lib = Library(root)
        api_book = lib.book("services.acme_cache.api")
        web_book = lib.book("services.acme_cache.web")
        apps = {"acme_cache": str(app)}

        assert stamp(api_book, str(app), [], audited=True, library=lib, apps=apps) == 0
        assert stamp(web_book, str(app), [], audited=True, library=lib, apps=apps) == 0

        reach_calls: list[tuple[str, tuple[str, ...]]] = []
        real_reach = stamp_cache.CodeReach

        class CountingReach(real_reach):
            def __init__(self, *args: Any, **kwargs: Any) -> None:
                reach_calls.append((args[0], args[2] if len(args) > 2 else ()))
                super().__init__(*args, **kwargs)

        monkeypatch.setattr(stamp_cache, "CodeReach", CountingReach)

        cache = StampCache()
        marks_now_full(web_book, str(app), library=lib, apps=apps, cache=cache)
        assert len(reach_calls) == 2

        reach_calls.clear()
        assert stale(web_book, str(app), library=lib, apps=apps) == 0
        assert len(reach_calls) == 2

        reach_calls.clear()
        assert verified(web_book, str(app), library=lib, apps=apps) == 0
        assert len(reach_calls) == 2

        web_reach = code_of(web_book, str(app))
        assert "legacy/old.py" not in web_reach.units
        assert "legacy/referenced.py" in web_reach.units


def test_a_book_read_at_a_commit_a_squash_took_away_is_still_compared(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root, app = _make_upstream_workspace(tmp_path)
    with alone():
        lib = Library(root)
        book = lib.book("services.acme_cache.api")
        assert stamp(book, str(app), [], audited=True, library=lib) == 0
        marks = book.folder / "STAMPS"
        lost = "0badc0de"
        marks.write_text(marks.read_text(encoding="utf-8").replace(_git(app, "rev-parse", "--short", "HEAD").strip(), lost), encoding="utf-8")
        capsys.readouterr()

        stale(book, str(app), library=lib)
        assert "ThirdOp" not in capsys.readouterr().out

        (app / "api/items.py").write_text((app / "api/items.py").read_text(encoding="utf-8").replace("return 3", "return 4"), encoding="utf-8")
        _git(app, "commit", "-q", "-am", "change")
        assert stale(book, str(app), library=lib) == 1
        assert f"ThirdOp: api/items.py::third_op (read at {lost}, which this checkout does not hold)" in capsys.readouterr().out


def test_a_file_that_came_is_listed_when_only_a_book_with_no_code_changed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root, app = _make_upstream_workspace(tmp_path)
    with alone():
        lib = Library(root)
        book, apps = lib.book("services.acme_cache.web"), {"acme_cache": str(app)}
        assert stamp(lib.book("services.acme_cache.api"), str(app), [], audited=True, library=lib, apps=apps) == 0
        assert stamp(book, str(app), [], audited=True, library=lib, apps=apps) == 0
        marks = book.folder / "STAMPS"
        lines = marks.read_text(encoding="utf-8").splitlines()
        at = next(at for at, line in enumerate(lines) if "::FirstOp" in line)
        element, _, _, source = lines[at].split()
        lines[at] = f"{element} {'0' * 8} - {source}"
        marks.write_text("\n".join(lines) + "\n", encoding="utf-8")
        (app / "web/late.py").write_text("def late():\n    return 1\n", encoding="utf-8")
        _git(app, "add", ".")
        _git(app, "commit", "-q", "-m", "late")
        capsys.readouterr()

        assert stale(book, str(app), library=lib, apps=apps) == 1
        assert "web/late.py" in capsys.readouterr().out


def test_an_app_in_a_folder_of_its_repository_is_told_the_files_that_moved_and_no_other(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    root, app = _make_upstream_workspace(tmp_path)
    shutil.rmtree(app / ".git")
    (app / "api/counted.py").write_text("def counted():\n    return 3\n", encoding="utf-8")
    items = app / "api/items.py"
    items.write_text("from api.counted import counted\n" + items.read_text(encoding="utf-8").replace("return 3", "return counted()"), encoding="utf-8")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", app.name)
    _git(tmp_path, "commit", "-q", "-m", "start")
    with alone():
        lib = Library(root)
        book = lib.book("services.acme_cache.api")
        assert stamp(book, str(app), [], audited=True, library=lib) == 0
        (app / "api/counted.py").write_text("def counted():\n    return 4\n", encoding="utf-8")
        (app / "api/late.py").write_text("def late():\n    return 1\n", encoding="utf-8")
        _git(tmp_path, "add", app.name)
        _git(tmp_path, "commit", "-q", "-m", "change")
        capsys.readouterr()

        assert stale(book, str(app), library=lib) == 1
        said = capsys.readouterr().out
        assert stale(book, str(app), library=lib, since="HEAD~1") == 1
        scoped = capsys.readouterr().out

    assert [line for line in said.splitlines() if line.startswith("    changed ")] == ["    changed api/counted.py"]
    assert "- api/late.py (1 commits: " in said
    assert "ThirdOp" in scoped and "- api/late.py" in scoped


def _shared_helper_workspace(tmp_path: Path) -> tuple[Library, Path]:
    app = tmp_path / "code_owes"
    _init_git(app, {
        "api/words.py": "def word():\n    return 'old'\n",
        "api/pages.py": "from api.words import word\n\ndef read_page():\n    return word()\n\ndef other_page():\n    return word()\n",
        "api/orders.py": "from api.words import word\n\ndef order():\n    return word()\n",
    })
    endpoint = (
        "class {name}(Endpoint):\n    '''{name}.'''\n    method, path, source = 'GET', '/{name}', '{source}'\n"
        "    def result():\n        return Answer(200, 'ok')\n"
    )
    root = _write(tmp_path / "artifacts", {
        "services/acme_owes/shared/__init__.py": "format = 1\n",
        "services/acme_owes/api/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('api', format=1, about='API.', app='api', entries=(Entry('api', 'http', address='api'),))\n"
        ),
        "services/acme_owes/api/items.py": "from ostler.book import Answer, Endpoint\n" + "".join(
            endpoint.format(name=name, source=source) for name, source in (
                ("ReadPage", "api/pages.py::read_page"), ("OtherPage", "api/pages.py::other_page"), ("Order", "api/orders.py::order"))),
    })
    return Library(root), app


def _commit(app: Path, name: str, old: str, new: str, message: str) -> None:
    path = app / name
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")
    _git(app, "commit", "-qam", message)


def test_a_story_owes_no_claim_that_was_unread_before_it(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    library, app = _shared_helper_workspace(tmp_path)
    book = library.book("services.acme_owes.api")
    assert stamp(book, str(app), ["ReadPage"], audited=False, library=library) == 0
    _commit(app, "api/words.py", "old", "new", "feat: say new\n\nStory: S-1")
    capsys.readouterr()

    assert verified(book, str(app), story="S-1", library=library) == 1
    said = capsys.readouterr().out
    assert ("ReadPage" in said, "OtherPage" in said, "Order" in said) == (True, False, False)

    assert stamp(book, str(app), ["ReadPage"], audited=False, library=library) == 0
    assert verified(book, str(app), story="S-1", library=library) == 0


def test_a_story_owes_an_unread_claim_whose_own_file_it_changed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    library, app = _shared_helper_workspace(tmp_path)
    book = library.book("services.acme_owes.api")
    _commit(app, "api/orders.py", "return word()", "return word() * 2", "feat: order two\n\nStory: S-1")
    capsys.readouterr()

    assert verified(book, str(app), story="S-1", library=library) == 1
    said = capsys.readouterr().out
    assert ("Order" in said, "Page" in said) == (True, False)


def test_a_claim_read_during_the_story_is_owed_again_when_the_story_changes_it_again(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    library, app = _shared_helper_workspace(tmp_path)
    book = library.book("services.acme_owes.api")
    _commit(app, "api/words.py", "old", "new", "feat: say new\n\nStory: S-1")
    assert stamp(book, str(app), ["OtherPage"], audited=False, library=library) == 0
    assert verified(book, str(app), story="S-1", library=library) == 0
    _commit(app, "api/words.py", "new", "newer", "fix: say newer\n\nStory: S-1")
    capsys.readouterr()

    assert verified(book, str(app), story="S-1", library=library) == 1
    said = capsys.readouterr().out
    assert ("OtherPage" in said, "ReadPage" in said) == (True, False)
