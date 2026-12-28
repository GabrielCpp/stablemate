"""Tests for format v1 C4 (declaration STAMPS, verified --story, migrate --all) and C5 (check, cases --summary, 1-hop affected)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from ostler.servicebook.commands import cases, check_project
from ostler.servicebook.loading import BookError, Library
from ostler.servicebook.migration import migrate
from ostler.servicebook.scope import affected
from ostler.servicebook.stamping import stale, stamp, verified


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


def test_declaration_stamps_upstream_propagation_and_verified_story(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    app = tmp_path / "code_c4"
    _init_git(app, {
        "api/items.py": "def list_items():\n    return []\n\ndef check_auth():\n    return True\n",
        "web/page.py": "def load_page():\n    return 'ok'\n",
    })
    root = _write(tmp_path / "artifacts", {
        "services/acme_c4a/shared/__init__.py": "format = 1\n",
        "services/acme_c4a/api/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('api', format=1, about='API.', app='api', entries=(Entry('api', 'http', address='api'),))\n"
        ),
        "services/acme_c4a/api/items.py": (
            "from ostler.book import Action, Answer, Endpoint, From, Gives, OneOf\n"
            "class ListAction(Action):\n"
            "    '''Lists items.'''\n"
            "    auth = OneOf('ok', 'bad', alone='caller', code='api/items.py::check_auth')\n"
            "    source = 'api/items.py::list_items'\n"
            "    def result(auth):\n"
            "        if auth == 'bad':\n"
            "            return Gives('denied')\n"
            "        return Gives('ok')\n"
            "class ListItems(Endpoint):\n"
            "    '''Lists items.'''\n"
            "    route = 'GET /items'\n"
            "    listed = From(ListAction)\n"
            "    source = 'api/items.py::list_items'\n"
            "    def result(listed):\n"
            "        if listed == 'denied':\n"
            "            return Answer(401, 'denied', name='Denied')\n"
            "        return Answer(200, 'ok', name='Ok')\n"
        ),
        "services/acme_c4a/web/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('web', format=1, about='Web.', app='web', entries=(Entry('ui', 'page', address='web'),))\n"
        ),
        "services/acme_c4a/web/page.py": (
            "from ostler.book import Action, From, Gives, Screen, Shows\n"
            "from services.acme_c4a.api.items import ListItems\n"
            "class LoadPage(Action):\n"
            "    '''Loads items.'''\n"
            "    items = From(ListItems, collapse={'ok': ('Ok',), 'denied': ('Denied',)}, code='web/page.py::load_page')\n"
            "    source = 'web/page.py::load_page'\n"
            "    def result(items):\n"
            "        _ = items == 'denied'\n"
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
    api = library.book("services.acme_c4a.api")
    web = library.book("services.acme_c4a.web")
    apps = {"acme_c4a": str(app)}

    with pytest.raises(BookError, match="cannot stamp over stale upstream"):
        stamp(web, str(app), [], audited=True, library=library, apps=apps)

    assert stamp(api, str(app), [], audited=True, library=library, apps=apps) == 0
    api_stamps = (api.folder / "STAMPS").read_text(encoding="utf-8")
    assert "ListAction.auth" in api_stamps
    assert stamp(web, str(app), [], audited=True, library=library, apps=apps) == 0
    web_stamps = (web.folder / "STAMPS").read_text(encoding="utf-8")
    assert "services.acme_c4a.api::ListItems" in web_stamps
    assert verified(web, str(app), library=library, apps=apps) == 0

    (app / "api/items.py").write_text("def list_items():\n    return [1]\n\ndef check_auth():\n    return True\n", encoding="utf-8")
    _git(app, "add", "api/items.py")
    _git(app, "commit", "-q", "-m", "feat: return item\n\nStory: S-99")
    assert stale(web, str(app), library=library, apps=apps) == 1
    assert "upstream element is stale" in capsys.readouterr().out
    assert verified(api, str(app), story="S-99", library=library, apps=apps) == 1
    capsys.readouterr()
    assert stale(api, str(app), library=library, apps=apps, story="S-99") == 1
    elements = capsys.readouterr().out.partition("\n## Stale elements\n")[2].partition("\n## Changed files no element names\n")[0]
    assert "- ListAction: api/items.py::list_items" in elements.splitlines()
    assert stamp(api, str(app), ["ListAction", "ListItems"], audited=False, library=library, apps=apps) == 0
    assert verified(api, str(app), story="S-99", library=library, apps=apps) == 0

    (app / "api/export.py").write_text("def export():\n    return 1\n", encoding="utf-8")
    _git(app, "add", "api/export.py")
    _git(app, "commit", "-q", "-m", "feat: export items\n\nStory: S-100")
    capsys.readouterr()
    assert stale(api, str(app), library=library, apps=apps, story="S-100") == 1
    files = capsys.readouterr().out.partition("\n## Changed files no element names\n")[2]
    assert files.splitlines() == ["- api/export.py"]

    capsys.readouterr()
    assert stale(web, str(app), library=library, apps=apps) == 1
    assert stale(web, str(app), library=library, apps=apps, story="S-100") == 0
    assert stale(web, str(app), library=library, apps=apps, story="S-99") == 1
    assert "- LoadPage.items: services.acme_c4a.api::ListItems" in capsys.readouterr().out.splitlines()

    _git(root, "init", "-q")
    _git(root, "config", "user.email", "dev@example.com")
    _git(root, "config", "user.name", "Dev")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "docs: add the books")
    items = root / "services/acme_c4a/api/items.py"
    items.write_text(items.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    _git(root, "commit", "-qam", "docs: restate the items\n\nStory: S-100")
    assert stale(web, str(app), library=library, apps=apps, story="S-100") == 1


def test_migrate_all_proposes_applies_and_rolls_back_atomically(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _write(tmp_path / "artifacts", {
        "services/acme_c4b/api/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('api', about='API.', app='api', entries=(Entry('api', 'http', address='api'),))\n"
        ),
        "services/acme_c4b/api/FORMAT": "0\n",
        "services/acme_c4b/api/state/item.py": (
            "from ostler.book import Field, Record\n"
            "class Item(Record):\n"
            "    '''Item.'''\n"
            "    id = Field(str)\n"
        ),
    })

    library = Library(root)
    assert migrate(library, None, all_repo=True, repository="acme_c4b") == 0
    plan_text = capsys.readouterr().out
    assert "shared\tservices/acme_c4b/shared/__init__.py\t1" in plan_text
    assert "remove\tservices/acme_c4b/api/FORMAT\t-" in plan_text
    assert "move\tservices/acme_c4b/api/state/item.py\tservices/acme_c4b/api/model/item.py" in plan_text

    bad_plan = tmp_path / "bad.plan"
    bad_plan.write_text(plan_text + "move\tservices/acme_c4b/api/missing.py\tservices/acme_c4b/api/x.py\n", encoding="utf-8")
    assert migrate(library, None, all_repo=True, repository="acme_c4b", plan_file=str(bad_plan)) == 1
    assert (root / "services/acme_c4b/api/FORMAT").is_file()
    assert not (root / "services/acme_c4b/shared/__init__.py").exists()

    good_plan = tmp_path / "good.plan"
    good_plan.write_text(plan_text, encoding="utf-8")
    assert migrate(library, None, all_repo=True, repository="acme_c4b", plan_file=str(good_plan)) == 0
    assert not (root / "services/acme_c4b/api/FORMAT").exists()
    assert (root / "services/acme_c4b/api/model/item.py").is_file()
    assert "format=1" in (root / "services/acme_c4b/api/service.py").read_text(encoding="utf-8")
    assert "format = 1" in (root / "services/acme_c4b/shared/__init__.py").read_text(encoding="utf-8")


def test_c5_project_check_summary_and_one_hop_affected(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    app = tmp_path / "code_c5"
    base = _init_git(app, {
        "infra/db.tf": "# table\n",
        "api/items.py": "def create_item():\n    return 1\n",
        "worker/handle.py": "def handle_created():\n    return 1\n",
        "web/page.py": "def submit():\n    return 1\n",
        "edge/proxy.py": "def edge_call():\n    return 1\n",
    })
    root = _write(tmp_path / "artifacts", {
        "services/acme_c5/shared/__init__.py": "format = 1\n",
        "services/acme_c5/stack/stack.yml": (
            "services:\n"
            "  api:\n    about: api\n    address: api\n"
            "  web:\n    about: web\n    address: web\n"
            "  worker:\n    about: worker\n    address: worker-q\n"
            "  edge:\n    about: edge\n    address: edge\n"
        ),
        "services/acme_c5/infra/service.py": "from ostler.book import Service\nservice = Service('infra', format=1, about='Infra.', app='infra')\n",
        "services/acme_c5/infra/res.py": (
            "from ostler.book import Resource\n"
            "class ItemsTable(Resource):\n"
            "    '''Items table.'''\n"
            "    kind = 'table'\n"
            "    source = 'infra/db.tf::'\n"
        ),
        "services/acme_c5/worker/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('worker', format=1, about='Worker.', app='worker', entries=(Entry('q', 'event', address='worker-q'),))\n"
        ),
        "services/acme_c5/worker/handle.py": (
            "from ostler.book import Heard, Logs, Nothing\n"
            "class OnItemCreated(Heard):\n"
            "    '''Handles created event.'''\n"
            "    message = 'item.created'\n"
            "    within = '5 seconds'\n"
            "    source = 'worker/handle.py::handle_created'\n"
            "    def result():\n"
            "        return Logs('ok'), Nothing('audit log only')\n"
        ),
        "services/acme_c5/api/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('api', format=1, about='API.', app='api', entries=(Entry('api', 'http', address='api'),))\n"
        ),
        "services/acme_c5/api/create.py": (
            "from ostler.book import Action, Answer, Endpoint, From, Gives, Sends\n"
            "from services.acme_c5.worker.handle import OnItemCreated\n"
            "class CreateAction(Action):\n"
            "    '''Creates item and emits event.'''\n"
            "    source = 'api/items.py::create_item'\n"
            "    def result():\n"
            "        return Gives('created'), Sends(OnItemCreated)\n"
            "class CreateItem(Endpoint):\n"
            "    '''Creates an item.'''\n"
            "    route = 'POST /items'\n"
            "    made = From(CreateAction)\n"
            "    source = 'api/items.py::create_item'\n"
            "    def result(made):\n"
            "        _ = made == 'created'\n"
            "        return Answer(201, 'created', name='Created')\n"
        ),
        "services/acme_c5/web/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('web', format=1, about='Web.', app='web', entries=(Entry('api', 'http', address='web'),))\n"
        ),
        "services/acme_c5/web/page.py": (
            "from ostler.book import Action, Answer, Endpoint, From, Gives\n"
            "from services.acme_c5.api.create import CreateItem\n"
            "class SubmitAction(Action):\n"
            "    '''Submits via API.'''\n"
            "    res = From(CreateItem, collapse={'ok': ('Created',)}, code='web/page.py::submit')\n"
            "    source = 'web/page.py::submit'\n"
            "    def result(res):\n"
            "        _ = res == 'ok'\n"
            "        return Gives('done')\n"
            "class WebSubmit(Endpoint):\n"
            "    '''Web submit.'''\n"
            "    route = 'GET /submit'\n"
            "    done = From(SubmitAction)\n"
            "    source = 'web/page.py::submit'\n"
            "    def result(done):\n"
            "        _ = done == 'done'\n"
            "        return Answer(200, 'ok', name='Ok')\n"
        ),
        "services/acme_c5/edge/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('edge', format=1, about='Edge.', app='edge', entries=(Entry('api', 'http', address='edge'),))\n"
        ),
        "services/acme_c5/edge/proxy.py": (
            "from ostler.book import Answer, Endpoint, From\n"
            "from services.acme_c5.web.page import WebSubmit\n"
            "class EdgeProxy(Endpoint):\n"
            "    '''2-hop caller.'''\n"
            "    route = 'GET /edge'\n"
            "    res = From(WebSubmit, collapse={'ok': ('Ok',)}, code='edge/proxy.py::edge_call')\n"
            "    source = 'edge/proxy.py::edge_call'\n"
            "    def result(res):\n"
            "        _ = res == 'ok'\n"
            "        return Answer(200, 'ok')\n"
        ),
    })

    library = Library(root)
    assert check_project(library, {}, strict=False, repository="acme_c5") == 0
    assert "1 unchecked (acme_c5)" in capsys.readouterr().out
    assert check_project(library, {}, strict=True, repository="acme_c5") == 1
    capsys.readouterr()

    assert cases(library, library.siblings("acme_c5"), [], since=None, app=None, summary_only=True) == 0
    summary = capsys.readouterr().out
    assert "Trust summary" in summary
    assert "api (format=1" in summary

    (app / "api/items.py").write_text("def create_item():\n    return 2\n", encoding="utf-8")
    _git(app, "add", "api/items.py")
    _git(app, "commit", "-q", "-m", "feat: change create_item")

    out_dir = tmp_path / "affected_out"
    assert affected(library, [library.book(m) for m in library.siblings("acme_c5")], app=str(app), since=base, out=str(out_dir)) == 0
    assert (out_dir / "affected.json").is_file()
    index = json.loads((out_dir / "affected.json").read_text(encoding="utf-8"))
    services_hit = {b["service"] for b in index["books"]}
    assert {"api", "web", "worker"} <= services_hit
    assert "edge" not in services_hit
    web_report = json.loads((out_dir / "web-affected.json").read_text(encoding="utf-8"))
    assert any(p["element"] == "WebSubmit" for p in web_report["promoted"])
    worker_report = json.loads((out_dir / "worker-affected.json").read_text(encoding="utf-8"))
    assert any(p["element"] == "OnItemCreated" for p in worker_report["promoted"])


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
