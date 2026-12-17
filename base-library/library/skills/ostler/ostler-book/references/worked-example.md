# A worked example: the event viewer

These are whole files of one real book, played green against its app. The repository is
`event-viewer`. It holds a viewer service (an events API, a queue handler and its command), a
web page, an operator's command-line tool `evctl`, and the infrastructure. Its vendors are a
sign-in service and a feature-flag service. Copy the shapes, never the product's words.

## Contents

- [The viewer: front](#the-viewer-front)
- [The viewer: state](#the-viewer-state)
- [The viewer: business](#the-viewer-business)
- [The viewer: surface](#the-viewer-surface)
- [The viewer: proving](#the-viewer-proving)
- [The viewer: decisions, questions, stamps](#the-viewer-decisions-questions-stamps)
- [The web page](#the-web-page)
- [The command-line tool](#the-command-line-tool)
- [A vendor's book](#a-vendors-book)

The files every service shares, `shared/actors.py`, `shared/vendors.py`, `stack/stack.yml` and
the infrastructure's resources, are in [surroundings.md](surroundings.md).

## The viewer: front

`event-viewer/viewer/service.py`

```python
from ostler.book import Entry, Service

service = Service(
    "viewer",
    about="Keeps every event of the company bus and lists the newest ones.",
    app="viewer",
    entries=(
        Entry("api", "http", address="viewer"),
        Entry("queue", "event", address="events-queue"),
        Entry("cli", "command", address="viewer"),
    ),
)
```

## The viewer: state

`event-viewer/viewer/state/stored_events.py`

```python
from datetime import datetime
from ostler.book import Field, Opaque, Record, State
from ...infra.storage.resource import EventsTable

class Event(Record):
    """Something that happened in the company, as the bus told it."""
    id = Field(str, least=1)
    type = Field(str, least=1)
    source = Field(str, least=1)
    detail = Field(dict)
    storedAt = Opaque(datetime, why="the handler reads its own clock")
    read_by = "ReadEvents"

class StoredEvents(State):
    """Every event the viewer has kept."""
    where = EventsTable
    each = Event
    permitted = ("absent", "kept")
```

`event-viewer/viewer/state/signing_keys.py`

```python
from ostler.book import InMemory, State
from services.third_party.auth0.api.tokens.operation import ReadSigningKeys
from ...infra.programs.resource import ViewerApi

class SigningKeys(State):
    """The API's copy of the keys that sign readers' tokens. It is lost on a restart."""
    where = InMemory(ViewerApi)
    copy_of = ReadSigningKeys
    permitted = ("fetched under ten seconds ago", "fresh", "old or never fetched")
    starts = "old or never fetched"
```

`event-viewer/viewer/state/key_in_use.py`

```python
from ostler.book import State
from services.third_party.auth0.api.tokens.operation import ReadSigningKeys

class KeyInUse(State):
    """The key that signs new tokens, set against the keys the API holds."""
    where = ReadSigningKeys
    permitted = ("held by the API", "made since the API read the keys")
```

## The viewer: business

`event-viewer/viewer/business/check_sign_in.py`

```python
from ostler.book import Action, From, Gives, OneOf, Writes
from services.third_party.auth0.api.tokens.operation import ReadSigningKeys
from ..state.key_in_use import KeyInUse
from ..state.signing_keys import SigningKeys

class CheckSignIn(Action):
    """Says whether a token belongs to somebody who signed in."""
    token = OneOf("good", "missing", "for another audience", "expired", "signed by a key nobody published",
                  alone="the caller sends it", code="viewer/auth.go::Verify")
    key = From(KeyInUse, code="viewer/auth.go::key")
    keys = From(SigningKeys, code="viewer/auth.go::key")
    service = From(ReadSigningKeys, "does not answer", code="viewer/auth.go::refresh")
    source = "viewer/auth.go::Verify"

    def result(token, key, keys, service):
        if token == "missing":
            return Gives("not signed in")
        forged = token == "signed by a key nobody published"
        held = key == "held by the API" and not forged
        fetches = keys == "old or never fetched" or keys == "fresh" and not held
        if fetches and service == "does not answer":
            return Gives("sign-in unreachable")
        known = held or fetches and not forged
        said = Gives("signed in" if known and token == "good" else "not signed in")
        if not fetches:
            return said
        read = Writes(SigningKeys, "fetched under ten seconds ago")
        if key == "held by the API":
            return said, read
        return said, read, Writes(KeyInUse, "held by the API")
```

`event-viewer/viewer/business/list_events.py`

```python
from ostler.book import Action, From, Gives, Newest
from ..state.detail_flag import DetailFlag
from ..state.stored_events import StoredEvents
from .check_sign_in import CheckSignIn

class ListEvents(Action):
    """Reads the newest events, with the detail of each for a reader whose flag is on."""
    reader = From(CheckSignIn)
    stored = Newest(StoredEvents, "unreachable", most=20,
                    code=("viewer/server.go::eventLimit", "viewer/store.go::Latest"))
    flag = From(DetailFlag, code="viewer/flags.go::ShowDetail")
    source = "viewer/server.go::events"

    def result(reader, stored, flag):
        if reader != "signed in":
            return reader
        if stored == "unreachable":
            return Gives("store unreachable")
        return Gives("the events", events=stored, detail=flag == "on" and stored != "none",
                     detail_unavailable=flag == "unknown")
```

`event-viewer/viewer/business/store_event.py`

```python
from ostler.book import Action, From, Gives, OneOf, Writes
from ..state.stored_events import Event, StoredEvents

class StoreEvent(Action):
    """Keeps an event once, however often it is delivered."""
    message = OneOf("an event", "not JSON", "no id", "no source", "no detail-type",
                    "a detail that is no object", of=Event,
                    code=("viewer/message.go::Parse", "viewer/message.go::validate"))
    event = From(StoredEvents, "cannot be kept", code="viewer/store.go::Put")
    source = "viewer/message.go::Process"

    def result(message, event):
        if message == "not JSON":
            return Gives("refused", why="<why it is not JSON>")
        if message == "a detail that is no object":
            return Gives("refused", why="detail must be a JSON object")
        if message != "an event":
            return Gives("refused", why="id, source and detail-type are required")
        if event == "cannot be kept":
            return Gives("cannot be kept")
        if event == "kept":
            return Gives("kept before")
        return Gives("kept now"), Writes(StoredEvents, "kept")
```

`event-viewer/viewer/business/settle_delivery.py`

```python
from ostler.book import Action, From, Gives, Writes
from ...infra.delivery.resource import EventsQueue
from ..state.deliveries import Deliveries
from .store_event import StoreEvent

class SettleDelivery(Action):
    """Takes a message off the queue once its event is kept. One failed try puts it aside."""
    queue = From(EventsQueue, "cannot be read", "cannot remove the message",
                 code="viewer/handle.go::handle")
    event = From(StoreEvent)
    source = "viewer/handle.go::handle"

    def result(queue, event):
        if queue == "cannot be read":
            return Gives("nothing taken")
        if event == "refused" or event == "cannot be kept":
            return event, Writes(Deliveries, "put aside")
        if queue == "cannot remove the message":
            return Gives("kept, not removed"), Writes(Deliveries, "put aside")
        return event, Writes(Deliveries, "removed")
```

## The viewer: surface

`event-viewer/viewer/surface/api/read_events.py`

```python
from ostler.book import Answer, Endpoint, From
from ....shared.actors import reader
from ....shared.vendors import programs_report
from ...business.check_sign_in import CheckSignIn
from ...business.list_events import ListEvents

class ReadEvents(Endpoint):
    """Lists the 20 newest events to a signed-in reader."""
    route = "GET /api/events"
    by = reader
    headers = {"Authorization": CheckSignIn.token}
    read = From(ListEvents)
    calls = programs_report
    source = "viewer/server.go::Routes"

    def result(read):
        if read == "sign-in unreachable":
            return Answer(503, "sign-in unavailable")
        if read == "not signed in":
            return Answer(401, "unauthorized")
        if read == "store unreachable":
            return Answer(502, "store unavailable")
        return Answer(200, events=read.events, detail=read.detail,
                      detailUnavailable=read.detail_unavailable)
```

`event-viewer/viewer/surface/queue/event_arrived.py`

```python
from ostler.book import From, Heard, Logs, Nothing
from ....infra.delivery.resource import EventsDeadLetters, EventsQueue
from ....shared.actors import bus
from ...business.settle_delivery import SettleDelivery
from ...business.store_event import StoreEvent

class EventArrived(Heard):
    """Takes every event the bus delivers, whatever its type."""
    message = "{type}"
    by = bus
    comes_from = EventsQueue
    failed = EventsDeadLetters
    within = "10 seconds"
    takes = {"body": StoreEvent.message}
    settled = From(SettleDelivery)
    source = "viewer/handle.go::handle"

    def result(settled):
        if settled == "nothing taken":
            return Logs("receive: <why>"), Nothing("it asks again after one second")
        if settled == "refused":
            return Logs(f"rejected message, left for the dead-letter queue: {settled.why}")
        if settled == "cannot be kept":
            return Logs("store event <id>: <why>")
        if settled == "kept, not removed":
            return Logs("delete: <why>")
        if settled == "kept before":
            return Logs("event <id> already stored")
        return Logs("stored event <id>")
```

## The viewer: proving

`event-viewer/viewer/proving/fixtures.py`

```python
from ostler.book import fixture, until
from ...shared.actors import bus, reader
from ...evctl.proving.fixtures import placed_order
from ..surface.api.read_events import ReadEvents
from ..state.stored_events import Event
from ..surface.queue.event_arrived import EventArrived

@fixture(Event)
def new_event(type="OrderPlaced", source="com.example.orders", detail={"orderId": "o-1"}):
    """An event of any type, delivered by the bus. The list may not show it yet."""
    return (yield EventArrived.by(bus, type=type, source=source, detail=detail))

@fixture(Event)
def listed_event(order="o-1"):
    """An order event sent with evctl, which the list already shows."""
    event = yield placed_order(order=order)
    yield until(ReadEvents.by(reader), lambda answer: event in answer.events, within="10 seconds")
    return event
```

`event-viewer/viewer/proving/journeys.py`

```python
from ostler.book import Journey, until
from ...shared.actors import reader
from .fixtures import listed_event, new_event
from ..surface.api.read_events import ReadEvents

class SeeANewEvent(Journey):
    """A reader sees an event soon after it happens, above the one before it."""
    def steps(self):
        first = yield listed_event()
        second = yield new_event(type="UserRegistered")
        read = yield until(ReadEvents.by(reader), lambda answer: second in answer.events,
                           within="10 seconds")
        assert read.events.index(second) < read.events.index(first)
```

`event-viewer/viewer/proving/promises.py`

```python
from ostler.book import Promise, restart
from ...shared.actors import bus, reader
from ..surface.api.read_events import ReadEvents
from ..surface.queue.event_arrived import EventArrived
from .fixtures import listed_event, new_event

class EventsLast(Promise):
    """An event is still listed after the API restarts."""
    kind = "lasting"
    source = "viewer/store.go::Put"
    def steps(self):
        event = yield listed_event()
        yield restart("api")
        read = yield ReadEvents.by(reader)
        assert event in read.events

class KeptOnce(Promise):
    """An event the queue delivers twice is listed once."""
    kind = "repeated"
    source = "viewer/store.go::Put"
    def steps(self):
        event = yield new_event()
        yield EventArrived.by(bus, id=event.id)
        yield listed_event()
        read = yield ReadEvents.by(reader)
        assert [each.id for each in read.events].count(event.id) == 1
```

## The viewer: decisions, questions, stamps

`event-viewer/viewer/decisions/an-event-is-kept-once.md`

```text
story: none
date: 2026-12-16
elements: StoreEvent, StoredEvents, KeptOnce
status: accepted

The viewer keeps an event once, even when the queue delivers it twice. The queue promises to
deliver at least once, so a second copy is normal. Refusing the copy was rejected, because the
queue would put a good event aside as one that failed.
```

`event-viewer/viewer/QUESTIONS.md`

```text
- ReadEvents: why are 20 events listed, and not a number the caller picks?
- SettleDelivery: why does one failed try put an event aside, when the queue can try again?
```

`event-viewer/viewer/STAMPS`, its first lines. `stamp` writes it.

```text
CheckSignIn     15450995  viewer/auth.go::Verify
CheckSignIn     0354c88a  viewer/auth.go::key
CheckSignIn     6cbc4b6e  viewer/auth.go::refresh
ListEvents      9b75e313  viewer/server.go::events
ListEvents      074b7fd2  viewer/server.go::eventLimit
```

## The web page

`event-viewer/web/state/page_list.py`

```python
from ostler.book import InBrowser, State

class PageList(State):
    """What the page read last. It is lost when the page is closed or loaded again."""
    where = InBrowser("the page")
    permitted = ("nothing read yet", "rows", "rows with details unavailable", "an empty list",
                 "an empty list with details unavailable")
```

`event-viewer/web/business/refresh_list.py`

```python
from ostler.book import Action, From, Gives, Writes
from ..state.page_flag import PageFlag
from ..state.page_list import PageList
from ..surface.api.forward_events import ForwardEvents
from .keep_signed_in import KeepSignedIn

class RefreshList(Action):
    """Reads the events again every five seconds, and keeps the last ones read when that fails."""
    reader = From(KeepSignedIn)
    answer = From(ForwardEvents, "unreachable", code="web/src/routes/+page.svelte::refresh")
    before = From(PageList, code="web/src/lib/list.js::failed")
    flag = From(PageFlag, code="web/src/routes/+page.svelte::watchFlag")
    source = ("web/src/routes/+page.svelte", "web/src/lib/list.js::answered",
              "web/src/lib/list.js::detailText")

    def result(reader, answer, before, flag):
        if reader == "must sign in" or reader == "sign-in failed":
            return reader
        column = flag == "on"
        if reader == "no token" or answer == "unreachable" or answer.code != 200:
            rows = "none" if before == "nothing read yet" else "those read before"
            return Gives("the list", now=before, server_down=True, column=column, rows=rows,
                         in_detail="as read before")
        now = "an empty list" if answer.events == "none" else "rows"
        if answer.detailUnavailable:
            now = f"{now} with details unavailable"
        return (Gives("the list", now=now, server_down=False, column=column, rows=answer.events,
                      in_detail="the detail" if answer.detail else "…"),
                Writes(PageList, now))
```

`event-viewer/web/surface/ui/event_list.py`

```python
from ostler.book import Call, From, GoesTo, Part, Screen, Shows
from services.third_party.auth0.ui.sign_in.screen import SignInPage
from ....shared.actors import reader
from ....shared.vendors import launchdarkly, pages_report
from ...business.refresh_list import RefreshList

class EventList(Screen):
    """The newest events, one row each, read again every five seconds."""
    path = "/"
    by = reader
    others_see = SignInPage
    reads = (Call(launchdarkly, "ReadFlagsInBrowser"), *pages_report)

    title = Part("heading", "Events")
    server_down = Part("alert", "Can't reach the server. Retrying every 5 seconds.")
    details_down = Part("status", "Details unavailable: the flag service can't be reached.")
    empty = Part("paragraph", "No events yet.")
    table = Part("table", "Events")
    type = Part("columnheader", "Type", inside="table")
    origin = Part("columnheader", "Source", inside="table")
    stored = Part("columnheader", "Stored", inside="table")
    detail = Part("columnheader", "Detail")

    read = From(RefreshList)
    source = "web/src/routes/+page.svelte"

    def result(read):
        if read == "must sign in":
            return GoesTo(SignInPage)
        if read == "sign-in failed":
            return Shows("a blank page")
        shown = [EventList.title]
        if read.server_down:
            shown.append(EventList.server_down)
        if read.now == "rows with details unavailable" or read.now == "an empty list with details unavailable":
            shown.append(EventList.details_down)
        if read.now == "an empty list" or read.now == "an empty list with details unavailable":
            return Shows(*shown, EventList.empty)
        if not read.column:
            return Shows(*shown, EventList.table, rows=read.rows)
        return Shows(*shown, EventList.table, EventList.detail, rows=read.rows, in_detail=read.in_detail)
```

`event-viewer/web/proving/promises.py`

```python
from ostler.book import Promise, until
from ...shared.actors import reader
from ...viewer.proving.fixtures import new_event
from ..surface.ui.event_list import EventList

class NewEventsShowByThemselves(Promise):
    """An event that happens while the page is open shows without a reload."""
    kind = "arriving"
    source = "web/src/routes/+page.svelte"
    def steps(self):
        yield EventList.by(reader)
        event = yield new_event()
        yield until(EventList.by(reader), lambda answer: event in answer.events, within="15 seconds")
```

## The command-line tool

`event-viewer/evctl/business/read_newest.py`

```python
from ostler.book import Action, From, Gives, Impossible, Matches
from ...viewer.state.stored_events import Event
from ...viewer.surface.api.read_events import ReadEvents

class ReadNewest(Action):
    """Asks the viewer for its newest events, and keeps only those of one type when it is given."""
    type = Matches(Event.type, default="every type", code="evctl/main.go::list")
    answer = From(ReadEvents, "unreachable", "not a list of events", code="evctl/main.go::list")
    source = "evctl/main.go::list"

    def result(type, answer):
        if answer == "unreachable" or answer == "not a list of events":
            return answer
        if answer.code != 200:
            return Gives("refused", code=answer.code, said=answer.shape)
        if type == "every type":
            return Gives("the events", events=answer.events)
        if type == "in the list" and answer.events == "none":
            return Impossible("an empty list holds no type")
        if type == "only past the cut" and answer.events != "21, the oldest cut":
            return Impossible("nothing was cut")
        return Gives("the events", events="those of the type" if type == "in the list" else "none")
```

`event-viewer/evctl/surface/cli/evctl_list.py`

```python
from ostler.book import Answer, Command, From, OneOf, Setting
from ....shared.actors import reader
from ....viewer.surface.api.read_events import ReadEvents
from ...business.read_newest import ReadNewest

class EvctlList(Command):
    """Prints the newest events, one line each, and only those of one type when it is given."""
    typed = "evctl list"
    takes = {"--type": ReadNewest.type, "EVCTL_TOKEN": reader}
    options = OneOf("understood", "not understood", alone="the person types them",
                    code="evctl/main.go::list")
    address = Setting("EVCTL_API_URL", OneOf("an address", "not an address", of=ReadEvents),
                      code="evctl/main.go::list")
    read = From(ReadNewest)
    source = "evctl/main.go::list"

    def result(options, address, read):
        if options == "not understood":
            return Answer(2, "usage: evctl list [--type TYPE]")
        if address == "missing" or address == "empty":
            return Answer(2, "EVCTL_API_URL is not set: give it the events API address")
        if address == "not an address":
            return Answer(1, "<why it is no address>")
        if read == "unreachable":
            return Answer(1, "the events API did not answer: <why>")
        if read == "not a list of events":
            return Answer(1, "the events API answered something that is not a list of events: <why>")
        if read == "refused":
            return Answer(1, f"the events API answered {read.code}: {read.said}")
        if read.events == "none":
            return Answer(0, "no line")
        return Answer(0, "a line per event: <id> <type> <source>", events=read.events)
```

`event-viewer/evctl/surface/cli/evctl_send.py`

```python
from ostler.book import Answer, Command, From, Grant, OneOf, Setting
from ....infra.delivery.resource import CompanyBus
from ...business.send_order import SendOrder

class EvctlSend(Command):
    """Sends one order event from a terminal."""
    typed = "evctl send"
    takes = {"--order": SendOrder.order}
    options = OneOf("understood", "not understood", "no --order", alone="the person types them",
                    code="evctl/main.go::send")
    bus_name = Setting("EVCTL_BUS", default="company-bus",
                       code=("evctl/main.go::send", "evctl/main.go::defaultBus"))
    sent = From(SendOrder)
    needs = (Grant(CompanyBus, "put events"),)
    source = "evctl/main.go::send"

    def result(options, bus_name, sent):
        if options != "understood":
            return Answer(2, "usage: evctl send --order ID")
        if sent == "refused":
            return Answer(1, "the bus refused the event: <why>")
        name = "<EVCTL_BUS>" if bus_name == "given" else "company-bus"
        return Answer(0, f"sent OrderPlaced on {name}: <id>", id=sent.id)
```

`event-viewer/evctl/business/send_order.py`

```python
from ostler.book import Action, From, Gives, Sends, Text
from ...infra.delivery.resource import CompanyBus
from ...viewer.state.stored_events import Event
from ...viewer.surface.queue.event_arrived import EventArrived

class SendOrder(Action):
    """Puts an OrderPlaced event on the company bus, as the orders service does."""
    order = Text(alone="the person types it", code="evctl/main.go::send")
    bus = From(CompanyBus, "refuses the event", code="evctl/main.go::send")
    source = "evctl/main.go::send"

    def result(order, bus):
        if bus == "refuses the event":
            return Gives("refused")
        return Gives("sent", id=Event.id), Sends(EventArrived, type="OrderPlaced", source="com.example.orders",
                                    detail={"orderId": order})
```

`event-viewer/evctl/proving/fixtures.py`

```python
from ostler.book import fixture
from ...shared.actors import operator
from ...viewer.state.stored_events import Event
from ..surface.cli.evctl_send import EvctlSend

@fixture(Event)
def placed_order(order="o-1"):
    """An order event an operator sends to the bus with evctl. The list may not show it yet."""
    return (yield EvctlSend.by(operator, order=order))
```

## A vendor's book

A vendor book passes `documentation=`, points each `source` at a documentation page, and
describes its operations with `does`, `answers` and `change`, because it has no code to read.

`third_party/auth0/service.py`

```python
from ostler.book import Entry, Service

service = Service(
    "auth0",
    about="Keeps people's accounts and proves who they are.",
    documentation=("https://auth0.com/docs",),
    entries=(Entry("api", "http", address="sign-in"), Entry("ui", "page", address="sign-in")),
)
```

`third_party/auth0/api/tokens/action.py`

```python
from ostler.book import Action, Field, Rule
from ...model.records import User

class WrongPassword(Rule):
    """No account has this email and this password together."""
    message = "Wrong email or password."
    source = "https://auth0.com/docs/api/authentication/resource-owner-password-flow"
    def broken(self, records, asked) -> bool:
        return not records.all(User, email=asked.username, password=asked.password)

class ProvePerson(Action):
    """Gives a person the proof of who they are."""
    takes = {"grant_type": Field(str, one_of=("password",)), "username": User.email,
             "password": User.password}
    rules = (WrongPassword,)
    source = "https://auth0.com/docs/api/authentication/resource-owner-password-flow"
    def change(self, records, asked):
        return records
```

`third_party/auth0/api/tokens/operation.py`

```python
from ostler.book import Answer, Endpoint, Field, Listed, Opaque
from .action import ProvePerson, WrongPassword

token = {"access_token": Opaque(why="the vendor signs it"), "expires_in": Field(int)}

class SignInWithPassword(Endpoint):
    """Gives a person a token for their email and password."""
    route = "POST /oauth/token"
    takes = {**ProvePerson.takes, "client_id": Field(str), "client_secret": Field(str),
             "audience": Field(str)}
    does = ProvePerson
    answers = (Answer(200, token), Answer(403, refuses=WrongPassword))
    source = "https://auth0.com/docs/api/authentication/resource-owner-password-flow"

class SignInAsProgram(Endpoint):
    """Gives a program a token for its secret."""
    route = "POST /oauth/token"
    takes = {"grant_type": Field(str, one_of=("client_credentials",)), "client_id": Field(str),
             "client_secret": Field(str), "audience": Field(str)}
    answers = (Answer(200, token),)
    source = "https://auth0.com/docs/api/authentication/client-credentials-flow"

class ReadSigningKeys(Endpoint):
    """Publishes the keys that prove a token was signed here."""
    route = "GET /.well-known/jwks.json"
    answers = (Answer(200, {"keys": Listed({"kid": Opaque(), "n": Opaque(), "e": Opaque()})}),)
    source = "https://auth0.com/docs/secure/tokens/json-web-tokens/json-web-key-sets"
```

`third_party/auth0/api/users/fixtures.py`

```python
from ostler.book import fixture, secret, unique
from ...model.actors import admin
from ...model.records import User
from .operation import CreateUser

@fixture(User)
def new_user(email=unique("person-{}@example.com"), password=secret()):
    """A person who can sign in."""
    return (yield CreateUser.by(admin, email=email, password=password))
```
