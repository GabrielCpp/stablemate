---
name: ostler-book
description: "Writing a Format v1 service book in Python that ostler checks, turns into cases, and plays against the app: feature-grouped typed modules, instantiated `def result(self)` elements, generic `State[Record, Resource]`, `Condition`, `Validate`, `Frame`, and cross-book `From(Op, collapse=...)`. Load when editing anything under services/<repo>/<name>/, writing a first book, migrating a format=0 book, catching up with new commits, fixing a check or run finding, or filing a decision or product page."
tags: [standards, docs]
commit_lint: rules/lint.yml
---

# The service book

A service book describes one service as statically typed Python that `ostler` imports, checks, turns into cases, and plays against the running app. Every book keeps three logical layers (surface, business, state) co-located in feature modules so a reader can press `F12` from any screen or endpoint straight down to its stored `Record`, backing `State`, and infrastructure `Resource`.

Beside the feature modules sit `model/` (shared `State`, `Record`, and `Field` definitions), `shared/` (shared auth actions and `Frame`s), `proving/` (fixtures, journeys, promises), `decisions/` (the why), `QUESTIONS.md`, and `STAMPS`.

## The bar

A book is held to these at once. Fall back on them when no rule below covers the case.

- **True.** Every claim is one a play can observe on the running app.
- **Complete.** Every endpoint, screen, message, and command of the service is an element. `ostler book missing` names each source file no element reaches and each interaction no journey takes. It cannot see a behaviour nobody wrote inside a file that has an element, so compare the code with the book, file by file.
- **Sufficient.** A reader holding only the book and its stack can start the service, sign in as each actor, and reach every screen and call.
- **Intelligible.** The Python says what. A file under `decisions/` says why without restating shapes or statuses the Python already declares.
- **Technology agnostic.** A state names the product's own thing (`StoredEvents`), and points at an infrastructure `Resource` (`EventsTable`) for where it lives.
- **Type-checkable.** A book passes `ostler book check`, `ty check`, and `basedpyright` (`standard` mode) with zero diagnostics.

## Which side is true

Settle this before judging any finding.

- **Building a story: the written intent is true.** Intent is the story, its review answers, the decisions, and the product pages. Fix whichever side contradicts it. A seat that may not edit the app keeps the intent in the book, leaves the play red, and reports the finding.
- **Any other pass: the code is true for the elements.** Writing, migrating, or catching up a book states what the app does, bugs included.
- **A scenario: the manual is true, on every pass.** Its steps, numbers, order and time limits come from the use case it plays, never from the code. A play reports a step the app breaks as a `Bug`. Check that the scenario does what the step says, then leave it red and report the bug. Never loosen it.

What a pass cannot settle goes to `QUESTIONS.md` or to the operator.

## Where a book lives

A book sits in the artifacts folder at `services/<repo>/<name>/`, imported as `services.<repo>.<name>`. Every repository, service, folder, and file name must be a valid Python identifier (use underscores, never hyphens) so standard Python imports and editor `F12` resolve without hooks. The artifacts folder is `$STABLEMATE_ARTIFACTS_DIR`, else `artifacts_dir` in the stablemate config. A repository keeping books beside code sets `book: {home: repo}` in `agents.yml`, placing books at `services/<name>/`.

One service is one book. `agents.yml` lists every service of the repository:

```yaml
book:
  services: [viewer, web, evctl, infra]
```

A book change in the artifacts repository rides a branch named like the code branch. `ostler book branch` opens that branch as a worktree and prints the book root. `ostler book land` lands it on the artifacts base by rebase and fast-forward after the code lands.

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

Read [references/words.md](references/words.md) for the complete vocabulary and [references/worked-example.md](references/worked-example.md) for a complete typed book.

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

## Decisions, questions, and the four books

A decision lives at `decisions/<slug>.md` with header lines `story:`, `date:`, `elements:`, `status:`, a blank line, then prose stating the path taken, the rejected alternative, and why. `check` refuses any unknown element name in `elements:`.

Four books hold rules by authority order: **company** (`<artifacts>/company/<slug>.md`, written by people), **team** (`<artifacts>/teams/<team>/<slug>.md`, people), **product** (`<artifacts>/products/<product>/...`, agents), and **service** (`services/<repo>/<name>/`, agents), then stories. Report conflicts between levels without settling either side. See [references/filing.md](references/filing.md) when filing a decision or page.

## A call the app asks to send again

When an app refuses a call with a documented retry signal (such as 409 for a stale version or 503 with `Retry-After`), model that refusal as a typed `Answer` subclass and file a decision naming the race and the signal. A book never retries calls automatically; play any race-prone journey three times before committing and report undocumented non-determinism.

## The four kinds of work

Read [references/commands.md](references/commands.md) for full flags, outputs, and exit codes. Run only one `ostler book run` at a time.

- **Backfill (no book yet):** Run `workhorse-okf-book run python_book`, or write `service.py` (`format=1`), `model/`, `shared/`, feature modules, and `proving/` from the code. Close when `check --app`, `missing --app`, `ty check`, `basedpyright`, and `run` exit 0, then `stamp --audited`.
- **Migrate (format=0 to format=1):** Run `ostler book migrate [--all] <module> --app <root>` to inspect the proposed plan, refine it, apply with `--plan`, and convert remaining v0 declarations (`Rule`, `Text`/`Whole`/`Newest`/`Matches`, `Dependency`, `others_see`, `leads_to`, fake `State`s, `def result(...)` without `self`). Close on `check --app`, `ty check`, `basedpyright`, and `run`.
- **Catch-up (commits since stamp):** Run `ostler book stale <module> --app <root>` and `missing`, update changed elements, run `affected --since <commit>` and play selected journeys, then `stamp`.
- **Story delta:** Update the book and `decisions/` in the same change as the story code, closing on `check --app`, `ty check`, and green `run`.

## The commands

| Command | Purpose |
| --- | --- |
| `ostler book check [service] [--app APP] [--strict] [--before-build] [--env ENV]` | Static format, link, grant, `Unseen`, secret, and code-pointer verification |
| `ostler book cases [target] [--changed NAME] [--since COMMIT] [--app APP] [--summary]` | Outcome-grouped case tables and per-service trust summary |
| `ostler book migrate [service] [--all] [--app APP] [--plan FILE]` | Inspect or execute format migration plan |
| `ostler book run <module> [--only NAME] [--journey NAME] [--copy NAME] [--out DIR] [--fresh-data]` | Play journeys, promises, and cases against the local stack copy |
| `ostler book scenarios <module> [--write]` | Each manual use case with its scenario; `--write` drafts the missing ones |
| `ostler book missing <module> --app <root>` | Tracked source files no element reaches, interactions no journey takes, controls no interaction presses |
| `ostler book stale <module> --app <root>` | Elements whose stamped code changed |
| `ostler book stamp <module> [ELEMENT...] --app <root> [--audited]` | Update `STAMPS` hashes |
| `ostler book affected [service] --app <root> --since <commit> [--out DIR]` | Cases and journeys touched since a commit |
| `ostler book explain <module> <Element>` | Everything the books and decisions say about one element |
| `ostler book search <term> [--service <module>] [--kind KIND]` | Search elements and decisions across books |
| `ostler book pages [--level company\|team\|product] [--check\|--stale\|--stamp SLUG]` | List or check higher-level book pages |
| `ostler env up [target] [--copy NAME] [--fresh]` / `ostler env down [--copy NAME]` | Start or stop a local stack copy (`ostler book up/down` delegate to the same stack owner) |
| `ostler book branch` / `ostler book land` | Open or land the artifacts book branch |
