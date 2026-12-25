# The older form of a service book

A story whose book is still in the older form keeps that form. `service.py` of such a book does not import `ostler.words`, and `ostler book check` reads it as before. Read [words.md](words.md) for the vocabulary, [example.md](example.md) for a whole book and [commands.md](commands.md) for the flags. A new book never takes this form.

## The shape of a Format v1 book

```text
services/<repo>/
  stack/stack.yml                the services a play starts, and the secrets it makes
  stack/services/<name>.yml.j2   how one of them starts
  shared/__init__.py             format = 1 (must match every sibling Service.format)
  shared/actors.py               every Actor of the repository (no hardcoded emails or secrets)
  shared/errors.py               shared typed Answer error subclasses (optional)
  infra/                         the infrastructure's own book (format=1)
    service.py
    <feature>/resource.py        tables, buckets, queues, programs (runs=<Entry>), allows
  <name>/                        one service's book (format=1)
    service.py                   Service(..., format=1, entries=(...))
    model/                       State[Record, Resource], Record, and Field definitions only
    shared/                      shared auth Actions and UI Frames (never State or Record)
    <feature>.py or <feature>/   co-located Endpoints/Screens/Interactions + Actions + Outcomes
    proving/fixtures.py          @fixture(Record) generators using book operations only
    proving/journeys.py          multi-step Journey classes asserting domain fields
    proving/promises.py          Promise classes (always, repeated, lasting, arriving, timed)
    decisions/<slug>.md          the why of named elements
    QUESTIONS.md                 what the code does not say
    STAMPS                       code hashes written by `ostler book stamp`
services/third_party/<vendor>/   a vendor's book, shared by every repository
```

Every book file imports from `ostler.servicebook` and from other book modules directly, never from `ostler.book` (legacy format=0 alias) and never through retired `Dependency()` or `shared/vendors.py`.

## How a book says things

[words.md](words.md) holds the vocabulary and [example.md](example.md) a complete typed book.

**An element is a class with a one-sentence docstring and a single-root `source`.** Format v1 keeps one root `path::symbol` string in `source=` and attaches helper symbols via `code=` on declarations.

**Inputs are declared once on the class with their static type, and `result(self)` reads them on `self`.** For every combination, `ostler` instantiates the element with every declared attribute bound on `self` and calls `instance.result()`.

```python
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
```

**States are generic and narrow with `StrEnum`.** `class StoredEvents(State[Event, EventsTable]):` infers `each = Event` and `where = EventsTable` from its type arguments, and an inner `class Value(StrEnum):` populates `permitted` automatically. Only service-wide persistent or browser-local things are `State`s; per-request, actor, or relational preconditions belong in `Condition({...})`, and independent single-field bounds belong in `Validate({...})`.

**Outcomes are typed `Gives` and `Answer` subclasses.** Both use `@dataclass_transform(frozen_default=True)`. Narrowing a union with `match` and `assert_never(...)` catches missing branches in `ty`, `basedpyright`, and VS Code/Pylance before `ostler` runs.

**Cross-book calls use direct imports and exhaustive `collapse`.** Import the downstream `Operation` class directly. Use `Call(Op)` only for single-outcome side calls. Use `From(Op, *lost, sends={...}, collapse={...})` for any multi-outcome downstream operation, listing every reachable `Answer` subclass (plus `Unreachable` if included) in `collapse`.

**UI shells live on `Frame`, and every `Screen` and `Interaction` defines `result(self)`.** Put shared navigation, footers, and `{actor.email}` controls on a `Frame`. On a `Screen` with `by=`, check `self.actor` in `result(self)` to model unauthenticated and wrong-role redirects via `GoesTo(...)`, and reference parts via `self.<part>`. Every `Interaction` defines `result(self)` returning `GoesTo(...)` or `Shows(*parts, hides=())`.

**Outages and `Unseen` stay separated from playable cases.** Simulated outages (`From(..., Unreachable)`) print under `described, not tested directly`. Every `Unseen` requires `kind=` in `("runtime", "device", "clock", "cost", "external")` and optional verified `proven_in="path::test"`. Whole-operation `Unseen(Op, ...)` is refused whenever `Op` has playable cases; target specific combinations with `Op.case(...)` or value-scoped `Unseen` inside `Condition`.

## The world a play runs in

- **A stack starts empty.** Data no operation makes is loaded by a stack service with `once: true` and an `about` line explaining why.
- **A fixture uses only book operations.** Never run shell scripts or write database rows inside a fixture.
- **A fixture that depends on something else gets it as a user does.** What only another service or its command makes comes from that book's operation, imported and yielded in the fixture. A token comes from the app's own sign-in. A record that needs another yields that record's fixture first. Never invent an actor that writes to the queue or the table behind the real way in.
- **`Unseen` is for what no operation of any book can bring about.** A long chain of fixtures, an id inside a body or a token is no reason.
- **A list holds at least what the play made.** Assert membership, never exact global length.
- **A wait is `until(request, shows, within="10 seconds")`.** Never call `time.sleep` or `asyncio.sleep`.
- **Journeys assert domain fields, not transport internals.** Pass `expect=AnswerClass` to `.by(...)`; never assert raw `.code` or `.text`. A scenario is free of this, because its manual says what a person reads.
- **Secrets stay out of Python files.** Use `secret("name")`, `wrong_secret()`, or `unique(...)`; never hardcode passwords, tokens, keys, or email addresses in `Actor(...)` or dicts.

## Scenarios: the manual played on the app

When the artifacts folder holds manuals at `systems/<system>/manuals/*.md` for the book's repository, every use case (`## U1.`) has one scenario. `ostler book scenarios <module> --write` drafts the missing ones into `proving/scenarios.py`, and `check` refuses one that skips, rewords or proves nothing under a step.

```python
class EventsPageU1(Journey):
    """A reader wants to see the latest thing that happened first."""
    manual = "systems/event-viewer/manuals/events-page.md#U1"

    def steps(self):
        yield step("Two events happen, one after the other.")
        yield new_event(source="first")
        yield new_event(source="second")
        yield step("Open the page.")
        page = yield EventList.by(reader)
        yield step("Result: the later event is above the earlier one.")
        sources = [row["Source"] for row in page.seen.rows]
        assert sources.index("second") < sources.index("first")
```

Assert on `answer.seen`, which is what the page shows. The answer's other fields are what the server said. Where the page orders or trims rows otherwise than the server gave them, the `Shows` states that as plain text for `rows`, such as `rows="some"`. A play may report a `Wrong` and a `Bug` for one scenario: repair the book for the `Wrong`, and leave the `Bug`.

## A call the app asks to send again

When an app refuses a call with a documented retry signal (such as 409 for a stale version or 503 with `Retry-After`), model that refusal as a typed `Answer` subclass and file a decision naming the race and the signal. A book never retries calls automatically; play any race-prone journey three times before committing and report undocumented non-determinism.

