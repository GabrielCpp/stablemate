"""End-to-end runtime and static type-checker tests for Option 1 typed books (event-viewer)."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from ostler.servicebook.cases import Reader, listing
from ostler.servicebook.checking import check
from ostler.servicebook.commands import stack_of
from ostler.servicebook.loading import Library
from ostler.servicebook.outcomes import Outcomes
from ostler.servicebook.routes import Routes
from ostler.servicebook.values import Asked
from ostler.servicebook.wire import Said


def _write(root: Path, files: dict[str, str]) -> Path:
    for rel, body in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return root


def _typed_event_viewer(root: Path, repo: str = "ev_typed") -> Path:
    return _write(root, {
        f"services/{repo}/shared/__init__.py": "format = 1\n",
        f"services/{repo}/shared/actors.py": (
            "from __future__ import annotations\n"
            "from ostler.servicebook import Actor\n"
            "reader = Actor('reader')\n"
        ),
        f"services/{repo}/stack/stack.yml": (
            "services:\n"
            "  viewer:\n    about: Viewer API\n    address: viewer\n"
            "  web:\n    about: Web server\n    address: web\n"
        ),
        f"services/{repo}/viewer/service.py": (
            "from __future__ import annotations\n"
            "from ostler.servicebook import Entry, Service\n"
            "api_entry = Entry('api', 'http', address='viewer')\n"
            "service = Service('viewer', format=1, about='Lists newest events.', app='viewer', entries=(api_entry,))\n"
        ),
        f"services/{repo}/web/service.py": (
            "from __future__ import annotations\n"
            "from ostler.servicebook import Entry, Service\n"
            "web_entry = Entry('api', 'http', address='web')\n"
            "service = Service('web', format=1, about='Forwards viewer events.', app='web', entries=(web_entry,))\n"
        ),
        f"services/{repo}/infra/service.py": (
            "from __future__ import annotations\n"
            "from ostler.servicebook import Service\n"
            "service = Service('infra', format=1, about='Platform resources.', app='infra')\n"
        ),
        f"services/{repo}/infra/resources.py": (
            "from __future__ import annotations\n"
            "from ostler.servicebook import Grant, Resource\n"
            f"from services.{repo}.viewer.service import api_entry\n\n"
            "class ViewerApi(Resource):\n"
            "    '''Runs the viewer HTTP API.'''\n"
            "    kind = 'program'\n"
            "    runs = api_entry\n"
            "    source = 'infra/deploy.tf::viewer'\n\n"
            "class EventsTable(Resource):\n"
            "    '''DynamoDB table storing events.'''\n"
            "    kind = 'table'\n"
            "    allows = (Grant(ViewerApi, 'query', 'put'),)\n"
            "    source = 'infra/store.tf::aws_dynamodb_table.events'\n"
        ),
        f"services/{repo}/viewer/model/events.py": (
            "from __future__ import annotations\n"
            "from datetime import datetime\n"
            "from enum import StrEnum\n"
            "from ostler.servicebook import Field, Opaque, Record, State\n"
            f"from services.{repo}.infra.resources import EventsTable\n\n"
            "class Event(Record):\n"
            "    '''One event delivered on the company bus.'''\n"
            "    id = Field(str, least=1)\n"
            "    type = Field(str, least=1)\n"
            "    source = Field(str, least=1)\n"
            "    storedAt = Opaque(datetime)\n\n"
            "class StoredEvents(State[Event, EventsTable]):\n"
            "    '''Every event the viewer has kept.'''\n"
            "    class Value(StrEnum):\n"
            "        absent = 'absent'\n"
            "        kept = 'kept'\n"
        ),
        f"services/{repo}/viewer/read_events.py": (
            "from __future__ import annotations\n"
            "from typing import Literal, assert_never\n"
            "from ostler.servicebook import Action, Answer, Condition, Endpoint, From, Gives, Listed, Unreachable, Unseen, Writes\n"
            f"from services.{repo}.infra.resources import EventsTable\n"
            f"from services.{repo}.shared.actors import reader\n"
            f"from services.{repo}.viewer.model.events import Event, StoredEvents\n\n"
            "class SignedIn(Gives):\n    pass\n\n"
            "class NotSignedIn(Gives):\n    pass\n\n"
            "class SignInUnreachable(Gives):\n    pass\n\n"
            "class CheckSignIn(Action):\n"
            "    '''Checks whether the caller holds a valid reader token.'''\n"
            "    type Outcome = SignedIn | NotSignedIn | SignInUnreachable\n"
            "    caller = Condition({\n"
            "        'reader': reader,\n"
            "        'forged': Unseen(why='forged jwt', kind='runtime', proven_in='viewer/auth_test.go::TestForged'),\n"
            "    }, code='viewer/auth.go::Verify')\n"
            "    source = 'viewer/auth.go::Verify'\n\n"
            "    @staticmethod\n"
            "    def result(caller: Literal['reader', 'forged']) -> CheckSignIn.Outcome:\n"
            "        if caller == 'forged':\n"
            "            return NotSignedIn()\n"
            "        return SignedIn()\n\n"
            "class EventsListed(Gives):\n"
            "    events: Listed[Event, StoredEvents, Literal[20]]\n"
            "    empty: bool\n\n"
            "class StoreUnreachable(Gives):\n    pass\n\n"
            "class ListEvents(Action):\n"
            "    '''Reads the 20 newest events from storage.'''\n"
            "    type Outcome = EventsListed | StoreUnreachable | NotSignedIn | SignInUnreachable\n"
            "    auth = From(CheckSignIn)\n"
            "    stored = From(StoredEvents, Unreachable, code='viewer/store.go::Latest')\n"
            "    source = 'viewer/server.go::events'\n\n"
            "    @staticmethod\n"
            "    def result(auth: CheckSignIn.Outcome, stored: StoredEvents.Value | Unreachable) -> ListEvents.Outcome:\n"
            "        match auth:\n"
            "            case NotSignedIn() | SignInUnreachable():\n"
            "                return auth\n"
            "            case SignedIn():\n"
            "                pass\n"
            "            case _:\n"
            "                assert_never(auth)\n"
            "        match stored:\n"
            "            case Unreachable():\n"
            "                return StoreUnreachable()\n"
            "            case StoredEvents.Value.absent:\n"
            "                return EventsListed(events=Listed(Event, StoredEvents, most=20, newest_first=True), empty=True)\n"
            "            case StoredEvents.Value.kept:\n"
            "                return EventsListed(events=Listed(Event, StoredEvents, most=20, newest_first=True), empty=False)\n"
            "            case _:\n"
            "                assert_never(stored)\n\n"
            "class EventsResponse(Answer, code=200):\n"
            "    events: Listed[Event, StoredEvents, Literal[20]]\n"
            "    empty: bool\n\n"
            "class Unauthorized(Answer, code=401, shape='unauthorized'):\n    pass\n\n"
            "class BadGateway(Answer, code=502, shape='store unavailable'):\n    pass\n\n"
            "class ServiceUnavailable(Answer, code=503, shape='sign-in unavailable'):\n    pass\n\n"
            "class ReadEvents(Endpoint):\n"
            "    '''Lists the 20 newest events to a signed-in reader.'''\n"
            "    type Outcome = EventsResponse | Unauthorized | BadGateway | ServiceUnavailable\n"
            "    route = 'GET /api/events'\n"
            "    by = reader\n"
            "    needs = ((EventsTable, 'query'),)\n"
            "    read = From(ListEvents)\n"
            "    source = 'viewer/server.go::Routes'\n\n"
            "    @staticmethod\n"
            "    def result(read: ListEvents.Outcome) -> ReadEvents.Outcome:\n"
            "        match read:\n"
            "            case SignInUnreachable():\n"
            "                return ServiceUnavailable()\n"
            "            case NotSignedIn():\n"
            "                return Unauthorized()\n"
            "            case StoreUnreachable():\n"
            "                return BadGateway()\n"
            "            case EventsListed():\n"
            "                return EventsResponse(events=read.events, empty=read.empty)\n"
            "            case _:\n"
            "                assert_never(read)\n\n"
            "class Stored(Gives):\n    pass\n\n"
            "class PutEventAction(Action):\n"
            "    '''Stores one event.'''\n"
            "    stored = From(StoredEvents, code='viewer/store.go::Put')\n"
            "    source = 'viewer/store.go::Put'\n\n"
            "    @staticmethod\n"
            "    def result(stored: StoredEvents.Value) -> tuple[Stored, Writes]:\n"
            "        _ = stored == StoredEvents.Value.kept\n"
            "        return Stored(), Writes(StoredEvents, 'kept')\n\n"
            "class CreatedEvent(Answer, code=201, shape='stored'):\n    pass\n\n"
            "class PutEvent(Endpoint):\n"
            "    '''Stores an event.'''\n"
            "    route = 'POST /api/events'\n"
            "    needs = ((EventsTable, 'put'),)\n"
            "    put = From(PutEventAction)\n"
            "    source = 'viewer/store.go::Put'\n\n"
            "    @staticmethod\n"
            "    def result(put: Stored) -> CreatedEvent:\n"
            "        match put:\n"
            "            case Stored():\n"
            "                return CreatedEvent()\n"
        ),
        f"services/{repo}/web/forward_events.py": (
            "from __future__ import annotations\n"
            "from typing import Literal\n"
            "from ostler.servicebook import Answer, Endpoint, From, Listed, Unreachable\n"
            f"from services.{repo}.shared.actors import reader\n"
            f"from services.{repo}.viewer.model.events import Event, StoredEvents\n"
            f"from services.{repo}.viewer.read_events import BadGateway, EventsResponse, ReadEvents, Unauthorized\n\n"
            "class ForwardedEvents(Answer, code=200):\n"
            "    events: Listed[Event, StoredEvents, Literal[20]]\n\n"
            "class ForwardUnauthorized(Answer, code=401, shape='unauthorized'):\n    pass\n\n"
            "class ViewerUnavailable(Answer, code=502, shape='viewer unavailable'):\n    pass\n\n"
            "class ForwardEvents(Endpoint):\n"
            "    '''Forwards event reads to the viewer API.'''\n"
            "    route = 'GET /api/events'\n"
            "    by = reader\n"
            "    viewer = From(\n"
            "        ReadEvents,\n"
            "        Unreachable,\n"
            "        collapse={\n"
            "            'ok': (EventsResponse,),\n"
            "            'unauthorized': (Unauthorized,),\n"
            "            'unavailable': (BadGateway, Unreachable),\n"
            "        },\n"
            "        code='web/viewer.js::readEvents',\n"
            "    )\n"
            "    source = 'web/routes/api/events.js::GET'\n\n"
            "    @staticmethod\n"
            "    def result(viewer: Literal['ok', 'unauthorized', 'unavailable']) -> ForwardedEvents | ForwardUnauthorized | ViewerUnavailable:\n"
            "        if viewer == 'unauthorized':\n"
            "            return ForwardUnauthorized()\n"
            "        if viewer == 'unavailable':\n"
            "            return ViewerUnavailable()\n"
            "        return ForwardedEvents(events=Listed(Event, StoredEvents, most=20, newest_first=True))\n"
        ),
    })


def test_typed_event_viewer_passes_check_cases_and_live_hold(tmp_path: Path) -> None:
    root = _typed_event_viewer(tmp_path, "ev_typed_rt")
    library = Library(root)
    viewer = library.book("services.ev_typed_rt.viewer")
    web = library.book("services.ev_typed_rt.web")
    infra = library.book("services.ev_typed_rt.infra")

    assert viewer.elements["StoredEvents"].each is viewer.elements["Event"]
    assert viewer.elements["StoredEvents"].where is infra.elements["EventsTable"]
    assert viewer.elements["StoredEvents"].permitted == ("absent", "kept")

    assert check(library, infra, stack_of, None) == 0
    assert check(library, viewer, stack_of, None) == 0
    assert check(library, web, stack_of, None) == 0

    reader = Reader(library)
    routes = Routes(reader, ["services.ev_typed_rt.viewer", "services.ev_typed_rt.web"])
    read_op = viewer.elements["ReadEvents"]
    cases = reader.cases(read_op)
    text = listing(cases, routes.untested(read_op), unseen_entries=viewer.unseen)
    assert "list of Event (at most 20, newest first)" in text
    assert "Unseen (proven in viewer/auth_test.go::TestForged)" in text
    assert "described, not tested directly" in text

    outcomes = Outcomes(library)
    payload = {"events": [{"id": "e1", "type": "OrderPlaced", "source": "orders", "storedAt": "2026-12-18T12:00:00+00:00"}], "empty": False}
    met = outcomes.hold(read_op, Asked(None, {}), Said(200, "{}", payload), expect="EventsResponse", strict=True)
    assert len(met.view.events) == 1
    assert met.view.empty is False


def test_typed_event_viewer_passes_ty_and_catches_missing_match_case(tmp_path: Path) -> None:
    root = _typed_event_viewer(tmp_path, "ev_typed_tc")
    ty_in_venv = Path(sys.executable).parent / "ty"
    ty_bin = str(ty_in_venv) if ty_in_venv.exists() else (shutil.which("ty") or "ty")
    clean = subprocess.run(
        [ty_bin, "check", "--extra-search-path", str(root), str(root / "services" / "ev_typed_tc")],
        capture_output=True, text=True, timeout=60, check=False,
    )
    assert clean.returncode == 0, clean.stdout + clean.stderr

    read_file = root / "services/ev_typed_tc/viewer/read_events.py"
    broken = read_file.read_text(encoding="utf-8").replace(
        "            case StoreUnreachable():\n                return BadGateway()\n", ""
    )
    read_file.write_text(broken, encoding="utf-8")
    missing = subprocess.run(
        [ty_bin, "check", "--extra-search-path", str(root), str(read_file)],
        capture_output=True, text=True, timeout=60, check=False,
    )
    assert missing.returncode != 0
    assert "StoreUnreachable" in (missing.stdout + missing.stderr)
