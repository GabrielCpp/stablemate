"""Tests for format v1 C2: Frame/Screen/Interaction, exhaustive From collapse, Resource grants, and static invariants."""

from __future__ import annotations

from pathlib import Path

import pytest

from ostler.servicebook import stack as stack_module
from ostler.servicebook.cases import Reader
from ostler.servicebook.changes import Changes
from ostler.servicebook.checking import check
from ostler.servicebook.commands import stack_of
from ostler.servicebook.loading import Library
from ostler.servicebook.outcomes import Outcomes
from ostler.servicebook.shell import Ran
from ostler.servicebook.stack import StackError, read_stack
from ostler.servicebook.values import Asked
from ostler.servicebook.wire import Said


def _write(root: Path, files: dict[str, str]) -> Path:
    for rel, body in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return root


def _clean_repo(root: Path, repo: str = "acme_c2") -> Path:
    files = {
        "services/acme_c2/shared/__init__.py": "format = 1\n",
        "services/acme_c2/shared/actors.py": (
            "from ostler.book import Actor\n"
            "reader = Actor('reader')\n"
            "admin = Actor('admin')\n"
        ),
        "services/acme_c2/stack/stack.yml": (
            "accounts:\n"
            "  reader: local-reader\n"
            "seeds:\n"
            "  legacy_users:\n"
            "    why: legacy sha1 hashes cannot be created through the v2 API\n"
            "services:\n"
            "  api:\n"
            "    about: API server\n"
            "    address: api\n"
            "  web:\n"
            "    about: Web frontend\n"
            "    address: web\n"
        ),
        "services/acme_c2/infra/service.py": (
            "from ostler.book import Service\n"
            "service = Service('infra', format=1, about='Infra.', app='infra')\n"
        ),
        "services/acme_c2/infra/resources.py": (
            "from ostler.book import Grant, Resource\n"
            "from services.acme_c2.api.service import api_entry\n"
            "class ApiProgram(Resource):\n"
            "    '''Runs the API entry.'''\n"
            "    kind = 'program'\n"
            "    runs = api_entry\n"
            "    source = 'infra/api.tf::api'\n"
            "class ItemsTable(Resource):\n"
            "    '''Stores items.'''\n"
            "    kind = 'table'\n"
            "    allows = (Grant(ApiProgram, 'read', 'write'),)\n"
            "    source = 'infra/db.tf::items'\n"
        ),
        "services/acme_c2/api/service.py": (
            "from ostler.book import Entry, Service\n"
            "api_entry = Entry('api', 'http', address='api')\n"
            "service = Service('api', format=1, about='API.', app='api', entries=(api_entry,))\n"
        ),
        "services/acme_c2/api/model/item.py": (
            "from ostler.book import Field, Opaque, Record, State\n"
            "from services.acme_c2.infra.resources import ItemsTable\n"
            "class Item(Record):\n"
            "    '''One item.'''\n"
            "    id = Opaque()\n"
            "    title = Field(str, least=1, most=50)\n"
            "class StoredItems(State):\n"
            "    '''All stored items.'''\n"
            "    where = ItemsTable\n"
            "    each = Item\n"
            "    permitted = ('absent', 'kept')\n"
        ),
        "services/acme_c2/api/items.py": (
            "from ostler.book import Action, Answer, Endpoint, From, Gives, Listed, Writes\n"
            "from services.acme_c2.api.model.item import Item, StoredItems\n"
            "from services.acme_c2.infra.resources import ItemsTable\n"
            "class ListItemsAction(Action):\n"
            "    '''Reads items.'''\n"
            "    stored = From(StoredItems, code='api/items.py::list')\n"
            "    source = 'api/items.py::list'\n"
            "    def result(stored):\n"
            "        if stored == 'absent':\n"
            "            return Gives('empty')\n"
            "        return Gives('items', items=Listed(Item))\n"
            "class ListItems(Endpoint):\n"
            "    '''Lists all items as a top-level JSON array.'''\n"
            "    route = 'GET /items'\n"
            "    needs = ((ItemsTable, 'read'),)\n"
            "    listed = From(ListItemsAction)\n"
            "    source = 'api/items.py::list'\n"
            "    def result(listed):\n"
            "        if listed == 'empty':\n"
            "            return Answer(200, Listed(Item), name='Empty')\n"
            "        return Answer(200, Listed(Item), name='Items')\n"
            "class CreateItemAction(Action):\n"
            "    '''Creates an item.'''\n"
            "    stored = From(StoredItems, code='api/items.py::create')\n"
            "    source = 'api/items.py::create'\n"
            "    def result(stored):\n"
            "        _ = stored == 'kept'\n"
            "        return Gives('created', id=Item.id), Writes(StoredItems, 'kept')\n"
            "class CreateItem(Endpoint):\n"
            "    '''Creates an item.'''\n"
            "    route = 'POST /items'\n"
            "    needs = ((ItemsTable, 'write'),)\n"
            "    made = From(CreateItemAction)\n"
            "    source = 'api/items.py::create'\n"
            "    def result(made):\n"
            "        return Answer(201, id=made.id, name='Created')\n"
        ),
        "services/acme_c2/web/service.py": (
            "from ostler.book import Entry, Service\n"
            "service = Service('web', format=1, about='Web.', app='web', entries=(Entry('ui', 'page', address='web'),))\n"
        ),
        "services/acme_c2/web/shared/frame.py": (
            "from ostler.book import Frame, Part, Shows\n"
            "class AppFrame(Frame):\n"
            "    '''Main navigation shell.'''\n"
            "    nav = Part('navigation', 'Main')\n"
            "    badge = Part('status', '{actor.email}')\n"
            "    def result(actor):\n"
            "        if actor is None:\n"
            "            return Shows(AppFrame.nav)\n"
            "        return Shows(AppFrame.nav, AppFrame.badge)\n"
        ),
        "services/acme_c2/web/items_page.py": (
            "from ostler.book import Action, From, Gives, GoesTo, Interaction, Part, Screen, Shows, Unreachable\n"
            "from services.acme_c2.api.items import ListItems\n"
            "from services.acme_c2.shared.actors import reader\n"
            "from services.acme_c2.web.shared.frame import AppFrame\n"
            "class SignInPage(Screen):\n"
            "    '''Sign in page.'''\n"
            "    path = '/sign-in'\n"
            "    frame = None\n"
            "    heading = Part('heading', 'Sign In')\n"
            "    source = 'web/signin.tsx::SignIn'\n"
            "    def result():\n"
            "        return Shows(SignInPage.heading)\n"
            "class LoadItemsAction(Action):\n"
            "    '''Fetches items from backend API.'''\n"
            "    fetched = From(ListItems, Unreachable, collapse={'ok': ('Empty', 'Items'), 'down': (Unreachable,)}, code='web/items.ts::load')\n"
            "    source = 'web/items.ts::load'\n"
            "    def result(fetched):\n"
            "        if fetched == 'down':\n"
            "            return Gives('down')\n"
            "        return Gives('loaded')\n"
            "class ItemsPage(Screen):\n"
            "    '''Shows items table.'''\n"
            "    path = '/items'\n"
            "    by = reader\n"
            "    frame = AppFrame\n"
            "    table = Part('table', 'Items')\n"
            "    row = Part('row', inside=table)\n"
            "    alert = Part('alert', 'Down')\n"
            "    loaded = From(LoadItemsAction)\n"
            "    source = 'web/items.tsx::ItemsPage'\n"
            "    def result(actor, loaded):\n"
            "        if actor is None or actor == 'wrong role':\n"
            "            return GoesTo(SignInPage)\n"
            "        if loaded == 'down':\n"
            "            return Shows(ItemsPage.alert)\n"
            "        return Shows(ItemsPage.table)\n"
            "class GoHome(Interaction):\n"
            "    '''Clicks row.'''\n"
            "    on = ItemsPage\n"
            "    touches = ItemsPage.row\n"
            "    source = 'web/items.tsx::onRow'\n"
            "    def result():\n"
            "        return GoesTo(ItemsPage)\n"
        ),
    }
    if repo != "acme_c2":
        files = {k.replace("acme_c2", repo): v.replace("acme_c2", repo) for k, v in files.items()}
    return _write(root, files)


def test_clean_format_v1_repo_passes_check_and_list_binary_answers(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _clean_repo(tmp_path)
    library = Library(root)
    assert check(library, library.book("services.acme_c2.infra"), stack_of, None) == 0
    assert check(library, library.book("services.acme_c2.api"), stack_of, None) == 0
    assert check(library, library.book("services.acme_c2.web"), stack_of, None) == 0

    stack = read_stack(root / "services/acme_c2/stack/stack.yml", {}, tmp_path / "home")
    assert stack.accounts == {"reader": "local-reader"}
    assert "legacy_users" in stack.seeds

    api = library.book("services.acme_c2.api")
    outcomes = Outcomes(library)
    met = outcomes.hold(api.elements["ListItems"], Asked(None, {}), Said(200, '[{"id":"1","title":"A"}]', [{"id": "1", "title": "A"}]))
    assert len(met.view.items) == 1


@pytest.mark.parametrize(("idx", "rel", "extra", "needle"), [
    (
        1,
        "services/REPO/api/items.py",
        "\nclass OrphanAction(Action):\n    '''Unused.'''\n    source = 'api/x.py::o'\n    def result():\n        return Gives('x')\n",
        "orphan Action",
    ),
    (
        2,
        "services/REPO/web/items_page.py",
        "\nclass EmptyClick(Interaction):\n    '''Missing result.'''\n    on = ItemsPage\n    touches = ItemsPage.row\n    source = 'web/x.tsx::c'\n",
        "disconnected Interaction",
    ),
    (
        3,
        "services/REPO/api/items.py",
        "\nfrom ostler.book import OneOf\nclass BadParamAction(Action):\n    '''Ignores param.'''\n    flag = OneOf('a', 'b', alone='x', code='a.py::f')\n    source = 'a.py::f'\n    def result(flag):\n        return Gives('ok')\nclass BadParamOp(Endpoint):\n    '''Calls bad.'''\n    route = 'GET /bad'\n    x = From(BadParamAction)\n    source = 'a.py::f'\n    def result(x):\n        return Answer(200, 'ok')\n",
        "no branch of result() ever reads",
    ),
    (
        4,
        "services/REPO/api/items.py",
        "\nclass SilentMut(Endpoint):\n    '''Does nothing silently.'''\n    route = 'POST /silent'\n    source = 'a.py::s'\n    def result():\n        return Answer(200, 'ok')\n",
        "mutating outcome",
    ),
    (
        5,
        "services/REPO/web/items_page.py",
        "\nfrom services.REPO.api.items import ListItems as LI\nclass NonExhaustive(Action):\n    '''Misses Items outcome.'''\n    r = From(LI, collapse={'only_empty': ('Empty',)}, code='web/x.ts::ne')\n    source = 'web/x.ts::ne'\n    def result(r):\n        _ = r == 'only_empty'\n        return Gives('ok')\nclass NeScreen(Screen):\n    '''Uses ne.'''\n    path = '/ne'\n    frame = None\n    r = From(NonExhaustive)\n    source = 'web/x.ts::ne'\n    def result(r):\n        _ = r == 'ok'\n        return Shows()\n",
        "omits outcomes: Items",
    ),
    (
        6,
        "services/REPO/shared/actors.py",
        "\nbad_actor = Actor('bad', told={'email': 'test@example.com', 'password': 'secret123'})\n",
        "hardcoded password literal",
    ),
    (
        7,
        "services/REPO/api/items.py",
        "\nfrom ostler.book import Journey\nclass SingleErr(Journey):\n    '''Bad journey.'''\n    def steps(self):\n        r = yield CreateItem.by(None, expect='Created')\n        assert r.code == 201\n",
        "single-step error journey",
    ),
    (
        8,
        "services/REPO/api/items.py",
        "\nclass MissingNeeds(Endpoint):\n    '''Forgets needs.'''\n    route = 'GET /missing-needs'\n    listed = From(ListItemsAction)\n    source = 'api/items.py::list'\n    def result(listed):\n        _ = listed == 'empty'\n        return Answer(200, 'ok')\n",
        "omits it from `needs`",
    ),
])
def test_format_v1_invariants_refuse_violations(tmp_path: Path, capsys: pytest.CaptureFixture[str], idx: int, rel: str, extra: str, needle: str) -> None:
    repo = f"acme_c2_case_{idx}"
    root = _clean_repo(tmp_path, repo=repo)
    target = root / rel.replace("REPO", repo)
    target.write_text(target.read_text(encoding="utf-8") + extra.replace("REPO", repo), encoding="utf-8")
    mod = f"services.{repo}.web" if "/web/" in rel else f"services.{repo}.api"
    library = Library(root)
    assert check(library, library.book(mod), stack_of, None) == 1
    assert needle in capsys.readouterr().out


def test_seed_without_why_refused(tmp_path: Path) -> None:
    f = tmp_path / "stack.yml"
    f.write_text("seeds:\n  bad: {}\nservices:\n  api:\n    about: api\n    address: api\n", encoding="utf-8")
    with pytest.raises(StackError, match="must state a non-empty `why`"):
        read_stack(f, {}, tmp_path / "home")


@pytest.mark.parametrize(("code", "refused"), [(0, False), (3, True)])
def test_seed_job_runs_its_own_command_and_a_failure_is_told(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int, refused: bool) -> None:
    folder = _write(tmp_path / "stack", {
        "stack.yml": "seeds:\n  lock:\n    why: no step can take a permission away\nservices: {}\n",
        "services/lock.yml.j2": "image: busybox\ncommand: [sh, -c, chmod 555 $PLACE]\nenvironment: {ROOT: /work}\n",
    })
    stack = read_stack(folder / "stack.yml", {}, tmp_path / "home", copy_dir=tmp_path / "copy")
    stack.state = {"project": "acme-lock", "secrets": {}, "ports": {"gate": 9}}
    told: list[list[str]] = []

    def ran(command: list[str], **_: object) -> Ran:
        told.append(command)
        return Ran(code, "", "no such folder")

    monkeypatch.setattr(stack_module, "run", ran)
    monkeypatch.setattr(stack, "definition", stack.launch)
    if refused:
        with pytest.raises(StackError, match="the seed job lock failed: no such folder"):
            stack.prepare("lock", {"PLACE": "/work/case"})
    else:
        stack.prepare("lock", {"PLACE": "/work/case"})
    assert told[0][-4:] == ["busybox", "sh", "-c", "chmod 555 $PLACE"]
    assert {"ROOT=/work", "PLACE=/work/case"} <= set(told[0])


OWN_ENDPOINT = (
    "\nfrom ostler.book import Answer, Endpoint\n"
    "class PassItems(Endpoint):\n"
    "    '''Asks the API for the items, and passes them on.'''\n"
    "    route = 'GET /own/items'\n"
    "    entry = 'server'\n"
    "    {below}\n"
    "    source = 'web/server.ts::GET'\n"
    "    def result(got):\n"
    "        return Answer(502, name='Down') if got == 'down' else Answer(200, name='Passed')\n"
    "class ReadOwn(Action):\n"
    "    '''Reads the items through the page\'s own server.'''\n"
    "    got = From(PassItems, Unreachable, collapse={{'ok': ('Passed',), 'down': ('Down', Unreachable)}}, code='web/own.ts::own')\n"
    "    source = 'web/own.ts::own'\n"
    "    def result(got):\n"
    "        return Gives('down') if got == 'down' else Gives('loaded')\n"
    "class {reader}\n"
)
ASK_THE_API = "got = From(ListItems, Unreachable, collapse={'ok': ('Empty', 'Items'), 'down': (Unreachable,)}, code='web/server.ts::GET')"
OWN_PAGE = (
    "OwnPage(Screen):\n    '''Shows the items.'''\n    path = '/own'\n    frame = None\n"
    "    title = Part('heading', 'Own')\n    loaded = From(ReadOwn)\n    source = 'web/own.tsx::Own'\n"
    "    def result(loaded):\n        return Shows() if loaded == 'down' else Shows(OwnPage.title)"
)
OWN_SERVER = (
    "Again(Endpoint):\n    '''Reads the items again.'''\n    route = 'GET /again'\n    entry = 'server'\n"
    "    loaded = From(ReadOwn)\n    source = 'web/server.ts::again'\n"
    "    def result(loaded):\n        return Answer(502, name='Down') if loaded == 'down' else Answer(200, name='Passed')"
)


@pytest.mark.parametrize(("reader", "broken"), [(OWN_PAGE, 0), (OWN_SERVER, 1)], ids=["a page", "a server"])
def test_only_a_page_calls_the_endpoints_of_its_own_book(tmp_path: Path, capsys: pytest.CaptureFixture[str], reader: str, broken: int) -> None:
    repo = f"acme_own_{broken}"
    root = _clean_repo(tmp_path, repo=repo)
    page, service = (root / f"services/{repo}/web/{name}.py" for name in ("items_page", "service"))
    page.write_text(page.read_text(encoding="utf-8") + OWN_ENDPOINT.format(below=ASK_THE_API, reader=reader), encoding="utf-8")
    entry = "Entry('ui', 'page', address='web')"
    service.write_text(service.read_text(encoding="utf-8").replace(entry, f"{entry}, Entry('server', 'http', address='web')"), encoding="utf-8")
    library = Library(root)
    assert check(library, library.book(f"services.{repo}.web"), stack_of, None) == broken
    assert ("in its own book" in capsys.readouterr().out) == bool(broken)


def test_a_page_reaches_the_action_its_reads_name(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _clean_repo(tmp_path, repo="acme_reads")
    page = root / "services/acme_reads/web/items_page.py"
    page.write_text(page.read_text(encoding="utf-8") + (
        "\nclass ReadTheBadge(Action):\n    '''Reads what the badge counts.'''\n"
        "    got = From(ListItems, Unreachable, collapse={'ok': ('Empty', 'Items'), 'down': (Unreachable,)}, code='web/badge.ts::badge')\n"
        "    source = 'web/badge.ts::badge'\n"
        "    def result(got):\n        return Gives('down') if got == 'down' else Gives('loaded')\n"
        "class BadgePage(Screen):\n    '''Shows a title, whatever the badge read.'''\n    path = '/badge'\n    frame = None\n"
        "    title = Part('heading', 'Badge')\n    reads = (ReadTheBadge,)\n    source = 'web/badge.tsx::Badge'\n"
        "    def result():\n        return Shows(BadgePage.title)\n"
    ), encoding="utf-8")
    library = Library(root)
    broken = check(library, library.book("services.acme_reads.web"), stack_of, None)
    assert "orphan Action" not in capsys.readouterr().out
    assert broken == 0
    book = library.book("services.acme_reads.web")
    changes = Changes(Reader(library), [book.elements["BadgePage"]], None)
    assert changes.landing("web/badge.ts::badge") == {"web/badge.ts::badge"}
