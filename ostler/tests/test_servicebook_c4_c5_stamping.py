"""Check caching and upstream-digest isolation tests for format v1 books."""

from __future__ import annotations

from pathlib import Path

import pytest

from ostler.servicebook.loading import Library
from ostler.servicebook.stamping import stale, stamp
from test_servicebook_c4_c5 import _init_git, _write


def test_check_parses_code_of_once_for_format_v1_book(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from ostler.servicebook import checking, invariants_links, stamping
    from ostler.servicebook.commands import stack_of

    app = tmp_path / "code_once"
    _init_git(app, {"api/items.py": "def create_item():\n    return 1\n"})
    root = _write(tmp_path / "artifacts", {
        "services/acme_once/shared/__init__.py": "format = 1\n",
        "services/acme_once/stack/stack.yml": "services:\n  api:\n    about: api\n    address: api\n",
        "services/acme_once/api/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('api', format=1, about='API.', app='api', entries=(Entry('api', 'http', address='api'),))\n"
        ),
        "services/acme_once/api/create.py": (
            "from ostler.book import Action, Answer, Endpoint, From, Gives, Nothing\n"
            "class CreateAction(Action):\n"
            "    '''Creates item.'''\n"
            "    source = 'api/items.py::create_item'\n"
            "    def result():\n"
            "        return Gives('created'), Nothing('in-memory test only')\n"
            "class CreateItem(Endpoint):\n"
            "    '''Creates item.'''\n"
            "    route = 'POST /items'\n"
            "    made = From(CreateAction)\n"
            "    source = 'api/items.py::create_item'\n"
            "    def result(made):\n"
            "        _ = made == 'created'\n"
            "        return Answer(201, 'created', name='Created'), Nothing('in-memory test only')\n"
        ),
    })

    calls = 0
    real_code_of = stamping.code_of

    def counting_code_of(book, app_path, *, cache=None):
        nonlocal calls
        calls += 1
        return real_code_of(book, app_path, cache=cache)

    monkeypatch.setattr(checking, "code_of", counting_code_of, raising=False)
    monkeypatch.setattr(invariants_links, "code_of", counting_code_of)

    library = Library(root)
    assert checking.check(library, library.book("services.acme_once.api"), stack_of, str(app)) == 0
    assert calls == 1


def test_upstream_digest_ignores_unrelated_sibling_classes_in_same_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    app = tmp_path / "code_sib"
    _init_git(app, {
        "api/items.py": "def list_items():\n    return []\n\ndef other_op():\n    return 1\n",
        "web/page.py": "def load_page():\n    return 'ok'\n",
    })
    root = _write(tmp_path / "artifacts", {
        "services/acme_sib/shared/__init__.py": "format = 1\n",
        "services/acme_sib/api/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('api', format=1, about='API.', app='api', entries=(Entry('api', 'http', address='api'),))\n"
        ),
        "services/acme_sib/api/items.py": (
            "from ostler.book import Action, Answer, Endpoint, From, Gives\n"
            "class ListAction(Action):\n"
            "    '''Lists items.'''\n"
            "    source = 'api/items.py::list_items'\n"
            "    def result():\n"
            "        return Gives('ok')\n"
            "class ListItems(Endpoint):\n"
            "    '''Lists items.'''\n"
            "    route = 'GET /items'\n"
            "    listed = From(ListAction)\n"
            "    source = 'api/items.py::list_items'\n"
            "    def result(listed):\n"
            "        _ = listed == 'ok'\n"
            "        return Answer(200, 'ok', name='Ok')\n"
            "class OtherAction(Action):\n"
            "    '''Unrelated sibling action.'''\n"
            "    source = 'api/items.py::other_op'\n"
            "    def result():\n"
            "        return Gives('ok')\n"
        ),
        "services/acme_sib/web/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('web', format=1, about='Web.', app='web', entries=(Entry('ui', 'page', address='web'),))\n"
        ),
        "services/acme_sib/web/page.py": (
            "from ostler.book import Action, From, Gives, Screen, Shows\n"
            "from services.acme_sib.api.items import ListItems\n"
            "class LoadPage(Action):\n"
            "    '''Loads items.'''\n"
            "    items = From(ListItems, collapse={'ok': ('Ok',)}, code='web/page.py::load_page')\n"
            "    source = 'web/page.py::load_page'\n"
            "    def result(items):\n"
            "        _ = items == 'ok'\n"
            "        return Gives('done')\n"
            "class HomePage(Screen):\n"
            "    '''Home page.'''\n"
            "    path = '/'\n"
            "    frame = None\n"
            "    loaded = From(LoadPage)\n"
            "    source = 'web/page.py::load_page'\n"
            "    def result(loaded):\n"
            "        _ = loaded == 'done'\n"
            "        return Shows()\n"
        ),
    })

    library = Library(root)
    api = library.book("services.acme_sib.api")
    web = library.book("services.acme_sib.web")
    apps = {"acme_sib": str(app)}
    assert stamp(api, str(app), [], audited=True, library=library, apps=apps) == 0
    assert stamp(web, str(app), [], audited=True, library=library, apps=apps) == 0
    assert stale(web, str(app), library=library, apps=apps) == 0

    items = root / "services/acme_sib/api/items.py"
    items.write_text(
        items.read_text(encoding="utf-8").replace("Unrelated sibling action.", "Unrelated sibling action, reworded."),
        encoding="utf-8",
    )
    capsys.readouterr()
    assert stale(web, str(app), library=library, apps=apps) == 0

    items.write_text(
        items.read_text(encoding="utf-8").replace("'''Lists items.'''\n    route = 'GET /items'", "'''Lists items, changed.'''\n    route = 'GET /items'"),
        encoding="utf-8",
    )
    capsys.readouterr()
    assert stale(web, str(app), library=library, apps=apps) == 1
    assert "- LoadPage.items: services.acme_sib.api::ListItems" in capsys.readouterr().out
