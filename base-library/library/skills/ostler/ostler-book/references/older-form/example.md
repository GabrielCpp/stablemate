# A worked example: the event viewer (Format v1)

A minimal, statically typed Format v1 book covering infrastructure, a Go HTTP API (`viewer`), and a forwarding web service (`web`). Every file passes `ostler book check`, `ty check`, and `basedpyright` (`standard` mode), and every hop from `ForwardEvents` down to `EventsTable` resolves with editor `F12`.

## Shared setup

`services/event_viewer/shared/__init__.py`

```python
format = 1
```

`services/event_viewer/shared/actors.py`

```python
from ostler.servicebook import Actor

reader = Actor("reader", about="Signed-in reader who views company events.")
```

## Infrastructure

`services/event_viewer/infra/service.py`

```python
from ostler.servicebook import Service

service = Service("infra", format=1, about="Platform resources.", app="infra")
```

`services/event_viewer/infra/resources.py`

```python
from ostler.servicebook import Grant, Resource
from services.event_viewer.viewer.service import api_entry

class ViewerApi(Resource):
    """Runs the viewer HTTP API."""

    kind = "program"
    runs = api_entry
    source = "infra/deploy.tf::viewer"

class EventsTable(Resource):
    """Stores ingested company events."""

    kind = "table"
    allows = (Grant(ViewerApi, "query", "put"),)
    source = "infra/store.tf::aws_dynamodb_table.events"
```

## Viewer service

`services/event_viewer/viewer/service.py`

```python
from ostler.servicebook import Entry, Service

api_entry = Entry("api", "http", address="viewer")
service = Service(
    "viewer",
    format=1,
    about="Lists newest events.",
    app="viewer",
    entries=(api_entry,),
)
```

`services/event_viewer/viewer/model/events.py`

```python
from datetime import datetime
from enum import StrEnum

from ostler.servicebook import Field, Opaque, Record, State
from services.event_viewer.infra.resources import EventsTable

class Event(Record):
    """One event delivered on the company bus."""

    id = Field(str, least=1)
    type = Field(str, least=1)
    source = Field(str, least=1)
    storedAt = Opaque(datetime)

class StoredEvents(State[Event, EventsTable]):
    """Every event the viewer has kept."""

    class Value(StrEnum):
        ABSENT = "absent"
        KEPT = "kept"
```

`services/event_viewer/viewer/read_events.py`

```python
from typing import Literal, assert_never

from ostler.servicebook import (
    Action,
    Answer,
    Condition,
    Endpoint,
    From,
    Gives,
    Listed,
    Unreachable,
    Unseen,
    Writes,
)
from services.event_viewer.infra.resources import EventsTable
from services.event_viewer.shared.actors import reader
from services.event_viewer.viewer.model.events import Event, StoredEvents

class SignedIn(Gives):
    pass

class NotSignedIn(Gives):
    pass

class SignInUnreachable(Gives):
    pass

class CheckSignIn(Action):
    """Checks whether the caller holds a valid reader token."""

    type Outcome = SignedIn | NotSignedIn | SignInUnreachable
    caller: Literal["reader", "forged"] = Condition(
        {
            "reader": reader,
            "forged": Unseen(why="forged jwt", kind="runtime", proven_in="viewer/auth_test.go::TestForged"),
        },
        code="viewer/auth.go::Verify",
    )
    source = "viewer/auth.go::Verify"

    def result(self) -> CheckSignIn.Outcome:
        if self.caller == "forged":
            return NotSignedIn()
        return SignedIn()

class EventsListed(Gives):
    events: Listed[Event, StoredEvents, Literal[20]]
    empty: bool

class StoreUnreachable(Gives):
    pass

class ListEvents(Action):
    """Reads the 20 newest events from storage."""

    type Outcome = EventsListed | StoreUnreachable | NotSignedIn | SignInUnreachable
    auth: CheckSignIn.Outcome = From(CheckSignIn)
    stored: StoredEvents.Value | Unreachable = From(StoredEvents, Unreachable, code="viewer/store.go::Latest")
    source = "viewer/server.go::events"

    def result(self) -> ListEvents.Outcome:
        match self.auth:
            case NotSignedIn() | SignInUnreachable():
                return self.auth
            case SignedIn():
                pass
            case _:
                assert_never(self.auth)
        match self.stored:
            case Unreachable():
                return StoreUnreachable()
            case StoredEvents.Value.ABSENT | StoredEvents.Value.KEPT:
                return EventsListed(
                    events=Listed(Event, StoredEvents, most=20, newest_first=True),
                    empty=self.stored == StoredEvents.Value.ABSENT,
                )
            case _:
                assert_never(self.stored)

class EventsResponse(Answer, code=200):
    events: Listed[Event, StoredEvents, Literal[20]]
    empty: bool

class Unauthorized(Answer, code=401, shape="unauthorized"):
    pass

class BadGateway(Answer, code=502, shape="store unavailable"):
    pass

class ServiceUnavailable(Answer, code=503, shape="sign-in unavailable"):
    pass

class ReadEvents(Endpoint):
    """Lists the 20 newest events to a signed-in reader."""

    type Outcome = EventsResponse | Unauthorized | BadGateway | ServiceUnavailable
    route = "GET /api/events"
    by = reader
    needs = ((EventsTable, "query"),)
    read: ListEvents.Outcome = From(ListEvents)
    source = "viewer/server.go::Routes"

    def result(self) -> ReadEvents.Outcome:
        match self.read:
            case SignInUnreachable():
                return ServiceUnavailable()
            case NotSignedIn():
                return Unauthorized()
            case StoreUnreachable():
                return BadGateway()
            case EventsListed():
                return EventsResponse(events=self.read.events, empty=self.read.empty)
            case _:
                assert_never(self.read)

class Stored(Gives):
    pass

class PutEventAction(Action):
    """Stores one event."""

    stored: StoredEvents.Value = From(StoredEvents, code="viewer/store.go::Put")
    source = "viewer/store.go::Put"

    def result(self) -> tuple[Stored, Writes]:
        _ = self.stored == StoredEvents.Value.KEPT
        return Stored(), Writes(StoredEvents, StoredEvents.Value.KEPT)

class CreatedEvent(Answer, code=201, shape="stored"):
    pass

class PutEvent(Endpoint):
    """Stores an event."""

    route = "POST /api/events"
    needs = ((EventsTable, "put"),)
    put: Stored = From(PutEventAction)
    source = "viewer/store.go::Put"

    def result(self) -> CreatedEvent:
        match self.put:
            case Stored():
                return CreatedEvent()
```

## Cross-book caller (`web`)

`services/event_viewer/web/forward_events.py`

```python
from typing import Literal, assert_never

from ostler.servicebook import Answer, Endpoint, From, Listed, Unreachable
from services.event_viewer.shared.actors import reader
from services.event_viewer.viewer.model.events import Event, StoredEvents
from services.event_viewer.viewer.read_events import BadGateway, EventsResponse, ReadEvents, Unauthorized

class ForwardedEvents(Answer, code=200):
    events: Listed[Event, StoredEvents, Literal[20]]

class ForwardUnauthorized(Answer, code=401, shape="unauthorized"):
    pass

class ViewerUnavailable(Answer, code=502, shape="viewer unavailable"):
    pass

class ForwardEvents(Endpoint):
    """Forwards event reads to the viewer API."""

    route = "GET /api/events"
    by = reader
    viewer: Literal["ok", "unauthorized", "unavailable"] = From(
        ReadEvents,
        Unreachable,
        collapse={
            "ok": (EventsResponse,),
            "unauthorized": (Unauthorized,),
            "unavailable": (BadGateway, Unreachable),
        },
        code="web/viewer.js::readEvents",
    )
    source = "web/routes/api/events.js::GET"

    def result(self) -> ForwardedEvents | ForwardUnauthorized | ViewerUnavailable:
        match self.viewer:
            case "unauthorized":
                return ForwardUnauthorized()
            case "unavailable":
                return ViewerUnavailable()
            case "ok":
                return ForwardedEvents(events=Listed(Event, StoredEvents, most=20, newest_first=True))
            case _:
                assert_never(self.viewer)
```
