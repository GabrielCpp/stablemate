---
name: ostler-book
description: "Writing a service's book, the Python ostler plays against the app in three layers: surface, business and state, with the proving, decisions and stack beside them. Load when editing anything under a book's services/<repo>/<name>/, writing a first book, upgrading an old-form book, catching a book up with new commits, fixing a check or run finding, or filing a decision or a product page."
commit_lint: rules/lint.yml
applyTo: "**/services/**/service.py, **/services/**/surface/**/*.py, **/services/**/business/**/*.py, **/services/**/state/**/*.py, **/services/**/proving/**/*.py, **/services/**/shared/**/*.py, **/services/**/resource.py, **/services/**/stack/stack.yml, **/services/**/decisions/*.md, **/services/**/STAMPS"
tags: [standards, docs]
---

# The service book

A service book is one service written as Python that ostler can play. It says what a person or
a program can ask of the service, what the service decides, and what it keeps. Ostler builds
every case from the book, plays each case against the running app, and reports where the two
differ.

A book has three layers. Each layer names only the layer below it.

- **Surface** is what a caller meets: an endpoint, a queue message, a screen, a command.
- **Business** is what the service decides: an action and the rules it applies.
- **State** is what the service keeps, and where it keeps it.

Beside the layers sit `proving/` (fixtures, journeys, promises), `decisions/` (the why), and
`STAMPS` (which code each element was last read against).

## The bar

A book is held to these at once. Fall back on them when no rule below covers the case.

- **True.** Every claim is one a play can show on the running app. A claim no call, screen,
  message or command can observe stays out.
- **Complete.** Every endpoint, screen, message and command of the service is an element.
  `ostler book missing` names each source file no element reaches.
- **Sufficient.** A reader holding only the book and its stack can start the service, sign in
  as each actor, and reach every screen and call.
- **Intelligible.** The Python says what. A file under `decisions/` says why. A decision names
  its elements and never restates a shape or a status the Python declares.
- **Technology agnostic.** A state names the product's own thing, as in "every event the viewer
  has kept". The database, queue or cache that holds it is a resource the state points at.
- **About the product.** A book covers what the product does. Concurrency, retries and restarts
  belong to the app's own tests, except where the service promises them. A wait is an `until`
  on what the app shows, never a timer.

## Which side is true

Settle this before you judge any finding.

- **Building a story: the written intent is true.** Intent is the story, its review answers, the
  decisions and the pages. What contradicts it is false, in the book or in the app, and the
  false side is fixed. A seat that may not edit the app keeps the intent in the book, leaves
  the play red, and reports the claim, the call and the answer to whoever fixes the app.
- **Any other pass: the code is true.** Writing, upgrading or catching up a book states what
  the app does, a bug included.

A book states one behaviour and keeps no record of a defect. What a pass cannot settle goes
to `QUESTIONS.md` or to the operator.

## Where a book lives

A book sits in the artifacts folder at `services/<repo>/<name>/`, and its module is
`services.<repo>.<name>`. `<repo>` is the repository's name in lower case, with `.` and `_`
written as `-`. The artifacts folder is `$STABLEMATE_ARTIFACTS_DIR`, else `artifacts_dir` in the
stablemate config. A repository that keeps its book with its code sets `book: {home: repo}` in
`agents.yml`, and its book is `services/<name>/` with the module `services.<name>`.

One service is one book. The repository's `agents.yml` lists its services, and each name is a
folder under `services/<repo>/`:

```yaml
book:
  services: [viewer, web, evctl, infra]
```

The owner of the repository decides that list. A web app, a command-line tool with code of its
own, and the infrastructure that deploys them are each a service with its own book.

A book change is committed in the artifacts repository on a branch named like the code branch
of the same work. `ostler book branch` opens that branch as a worktree and prints the book
root. `ostler book land` lands it on the artifacts base by rebase and fast-forward, after the
code lands. A change made on the code's base branch commits its book on the artifacts base.
With `book.home: repo` the book rides the code's own branch and commit.

## The shape of a book

```text
services/<repo>/
  stack/stack.yml                the services a play starts, and the secrets it makes
  stack/services/<name>.yml.j2   how one of them starts
  shared/actors.py               who asks: every Actor of the repository
  shared/vendors.py              every Dependency, Flag and shared Call
  infra/                         the infrastructure's own book
    service.py
    <feature>/resource.py        queues, tables, buses, programs and who may use them
  <name>/                        one service's book
    service.py                   Service(...) with its entries
    surface/api/                 Endpoint per file, under the entry named "api"
    surface/queue/               Heard per file
    surface/ui/                  Screen and Interaction
    surface/cli/                 Command per file
    business/                    Action and Rule per file
    state/                       State and the Record it holds
    proving/fixtures.py          how to make a record through the service
    proving/journeys.py          what a person lives through, step by step
    proving/promises.py          what holds across calls: a restart, a repeat, a wait
    decisions/<slug>.md          the why of named elements
    QUESTIONS.md                 what the code does not say
    STAMPS                       which code each element was read against
services/third_party/<vendor>/   a vendor's book, shared by every repository
```

Each folder under `surface/` is named for an entry of `service.py`. A surface folder holds the
kind of element its entry takes: `http` takes `Endpoint`, `event` takes `Heard`, `page` takes
`Screen` and `Interaction`, and `command` takes `Command`. File names are free. Ostler finds
every element by reading every `.py` file under the book, except under `stack/` and
`decisions/`. Two elements of one book never share a name.

A book file imports from `ostler.book` and from other book files, nothing else. A book of
another service is imported by its full module, as in
`from services.third_party.auth0.api.tokens.operation import ReadSigningKeys`. A book is in the
new form when its `service.py` passes `about=`. Any other book is in the old form, and the
four kinds of work below say how to bring it over.

## How a book says things

[references/words.md](references/words.md) holds every word, its parameters, and what `check`
refuses. [references/worked-example.md](references/worked-example.md) holds whole files of one
real book. Read both before you write an element.

**An element is a class with a sentence and a source.** The docstring is one sentence that says
what the element does for its caller. `source` is `path::symbol` from the app root, or a tuple
of them. A vendor's element points at a page of its documentation instead.

**An element declares on the class everything that can vary.** Each declaration is a class
attribute that names one thing the outcome depends on:

```python
class ListEvents(Action):
    """Reads the newest events, with the detail of each for a reader whose flag is on."""
    reader = From(CheckSignIn)
    stored = Newest(StoredEvents, "unreachable", most=20,
                    code=("viewer/server.go::eventLimit", "viewer/store.go::Latest"))
    flag = From(DetailFlag, code="viewer/flags.go::ShowDetail")
    source = "viewer/server.go::events"
```

**`result(...)` takes one plain parameter per declaration and returns outcomes.** It has no
`self`. Its parameters and the declarations match one to one, and a mismatch is a load error.
It returns one outcome or a tuple of them. An action may return a value it got from below
unchanged, as in `return reader`.

```python
    def result(reader, stored, flag):
        if reader != "signed in":
            return reader
        if stored == "unreachable":
            return Gives("store unreachable")
        return Gives("the events", events=stored, detail=flag == "on" and stored != "none",
                     detail_unavailable=flag == "unknown")
```

**Ostler builds the cases.** It calls `result` over every combination of the declared values.
The first value of each declaration is the normal one. A limit is tried on each side. Rows
that differ only in a value that changes nothing merge into one case. A combination that can
never happen returns `Impossible("why")`. `ostler book cases` prints the table, so read it
before you play.

**Every value is tied to what decides it.**

- `code=` points at the function that reads the value. Every declaration has one, except in a
  vendor's book.
- `of=` links the value to the element that decides it, in this book or another.
- `alone=` says why nothing in any book decides it, as in `alone="the caller sends it"`.
- A declaration with neither `of` nor `alone` is refused. `From` and `Newest` link by their
  first argument.

**Each layer names the one below with `From`.** A surface takes `From` an action. An action
takes `From` a state, another action, or an operation of another book. A surface never takes
`From` a state, because only an action reads or writes state.

**An outage is listed apart.** The extra names after the element in `From` and `Newest` are the
ways the layer below fails to answer, as in `From(ReadSigningKeys, "does not answer")`. The
outcome for each is written in `result`, and ostler lists those cases as "described, not tested
directly". A play cannot bring an outage about, so it never claims to have seen one.

**Ids are typed, so calls chain.** A `takes` names the record field a value comes from, as in
`takes = {"username": User.email}` or `takes = {"Authorization": CheckSignIn.token}`. A fixture
returns the record its call made. A later step sends that record's id, and the play carries the
value the app gave. A book never writes an id the app issues.

**The outcome words** are `Answer` for a caller, `Shows` and `GoesTo` for a screen, `Gives` for
an action, `Writes` for a state, `Sends` for a message out, `Logs` for a log line, `Nothing` and
`Impossible`. Each takes the product's words, as `Answer(401, "unauthorized")`. A value the
book cannot know is `<why it is not JSON>` in angle brackets.

## The world a play runs in

A play starts the repository's stack, plays every case, journey and promise, and reports what
differs. Write as if the app were shared and busy.

- **A stack starts empty.** It holds the vendors' stand-ins, the infrastructure, and the
  service. Data no operation of the service makes is loaded by a stack service with
  `once: true`, and its `about` line says why in one line.
- **A case makes what it acts on.** A fixture's steps use only what a book describes: a
  command, a request, a screen, a message, or another fixture. A fixture never runs a shell
  script and never writes a database row.
- **A list is read as holding at least what the play made.** A list may hold records the book
  never made. Assert that a record is in a list, never how long the list is. Order is compared
  only where the service promises one, as with `Newest`.
- **A play removes nothing from a place it did not start.** It deletes, cancels and edits no
  record it did not make.
- **A wait is `until(request, shows, within="10 seconds")`.** It reads again until `shows`
  holds or the time runs out. A wait never sleeps.
- **A promise names its kind.** `always`, `repeated`, `lasting`, `arriving` or `timed`.
  `restart("api")` restarts the program behind an entry inside a promise.
- **A finding has four kinds.** `Wrong`: the service and the book give different answers.
  `Missing`: the service does something no element declares. `Gone`: an element declares
  something the service no longer does. `Unplayed`: no step reached the element. Each names the
  element, the book's claim and what the service did. A play never knows which side is wrong.
  [Which side is true](#which-side-is-true) decides.

## Secrets

A book holds no password, token, key or email address. An actor's credentials are
`secret("name")`, and `stack/stack.yml` lists each name under `generates:`. A book run makes
those values, gives them to the stack's templates as `{{ secret["name"] }}`, and keeps them
out of the book. A fixture field that needs one takes `secret()` or `unique("person-{}@example.com")`.
Nothing a run makes is ever written into a book file.

## Decisions and questions

A decision is `decisions/<slug>.md`. Its header lines come first, then a blank line, then prose:

```text
story: none
date: 2026-12-16
elements: StoreEvent, StoredEvents, KeptOnce
status: accepted

The viewer keeps an event once, even when the queue delivers it twice. The queue promises to
deliver at least once, so a second copy is normal. Refusing the copy was rejected, because the
queue would put a good event aside as one that failed.
```

`story:` names the story the decision was settled for, or `none` for a book written from code.
`elements:` lists class names of this book, and `check` refuses a name it cannot find. The first
sentence states the path taken. The rest says the alternative rejected and what decided it.

A question the code does not answer goes to `QUESTIONS.md` as `- Element: question?`. A writer
from code never invents a why. A why settled outside a story is filed with
[references/filing.md](references/filing.md) open.

## The four books

Four books hold the rules, by how far each reaches.

| Book | Holds | Lives in | Written by |
| --- | --- | --- | --- |
| service | what one service does and why | `services/<repo>/<name>/` | agents |
| product | the product's words, constraints no story may break, where the truth of a calculation lives | `<artifacts>/products/<product>/<slug>.md`, or under `features/<feature>/` | agents |
| team | how one team builds across products | `<artifacts>/teams/<team>/<slug>.md` | people |
| company | rules every team follows | `<artifacts>/company/<slug>.md` | people |

The product is `book.product` in `agents.yml`, else the repository's name. The team is
`book.team`, and no team book is read without it. A page has header lines `date:` (required),
`sources:` and `status:`, a blank line, then prose whose first line is its statement. A page
names no story and no element. When two books disagree, the order of authority is company,
team, product, service decision, story. Report a conflict and settle neither side. An agent
writes a product page and never a team or company page. `ostler book pages` lists them.

## A book of an outside system

A vendor's book describes a system the product calls and has no code for. It passes
`documentation=` instead of `app=`, and passing both or neither is refused:

```python
service = Service(
    "auth0",
    about="Keeps people's accounts and proves who they are.",
    documentation=("https://auth0.com/docs",),
    entries=(Entry("api", "http", address="sign-in"), Entry("ui", "page", address="sign-in")),
)
```

It lives at `services/third_party/<vendor>/` and serves every repository. Each `source` is the
address of the documentation page that states it. Its declarations need no `code=`. A vendor's
book is never played alone. It is played through the books that call it, against the stand-in
its `Dependency` names with `stood_in_by=`. A calling book reaches it through `shared/vendors.py`,
as [references/surroundings.md](references/surroundings.md) shows.

## A call the app asks to send again

An app may refuse a call with a signal its contract documents as "send it again": a 409 that
names a stale version, or a 503 with `Retry-After`. The book states that refusal as an outcome,
as `Answer(409, "the order changed")`, and a decision names the race and the signal. A book has
no way to send a call again, and none is added.

A play that passes only some of the time points to a race. Play it three times before the
book's final commit. When a result changes between plays, find the call that differs. The app's
documented signal on it is an outcome the book states. No such signal means the app gives two
answers to one call, which no book can state. Report it, to the developer while a story is built
and to the operator otherwise.

## The four kinds of work

Each kind ends on commands that exit 0. Read [references/commands.md](references/commands.md)
for what each prints. `run` starts the stack in containers. Run one `run` at a time.

### Backfill: a service with no book

1. Launch `workhorse-okf-book run python_book --params '{"service": "<name>", "kind": "<kind>", "source_folder": "<folder>"}'`
   with no book in place, or write by hand with the steps below.
2. Write `service.py` with every entry, then `state/`, then `business/`, then `surface/`, from
   the code. Put actors in `shared/actors.py` and vendors in `shared/vendors.py`.
3. Lap until all three exit 0:
   - `ostler book check <module> --app <app root>` for the shape and every pointer.
   - `ostler book missing <module> --app <app root>` for source files no element names.
   - `ostler book run <module>` for what the app does.
4. Write `proving/` for the journeys a person lives through and the promises the service makes.
5. `ostler book stamp <module> --app <app root> --audited` once every element was read against
   the code.

### Upgrade: an old-form book to the three layers

1. Launch `workhorse-okf-book run python_book` on the service with its old-form book in place.
   The flow sets the old book aside in its run folder. `catch_up` names an old-form book for
   `python_book` and leaves it alone.
2. Write the new form from the code, as a backfill. Use the old book as a map only: what the
   service offers, where its code sits, what a person does.
3. Keep from the old book:
   - every file of `decisions/`, with `elements:` rewritten to the new class names;
   - the journeys a person lives through, rewritten as `proving/journeys.py`;
   - the names it gave to things, where the code does not contradict them;
   - the services and templates of its `ops/stack.yml`, merged into the repository's
     `stack/stack.yml`.
4. Wherever the old book and the code disagree, the code is true.
5. Close on the gates of a backfill: `check`, `missing` and `run` exit 0, then `stamp --audited`.

### Catch-up: commits since the book was stamped

1. Launch `workhorse-okf-book run catch_up --params '{"services": ["<name>"]}'`, or follow the
   steps by hand.
2. `ostler book stale <module> --app <app root>` lists each element whose code changed since its
   stamp. Read each one against the code, update it, then
   `ostler book stamp <module> ELEMENT... --app <app root>`.
3. `ostler book missing <module> --app <app root>` names new files. Write the elements they need.
4. `ostler book affected <module> --app <app root> --since <commit>` selects the journeys to play.
   Play them with `ostler book run <module> --journey <name>`.
5. Done when `stale`, `missing` and `check` exit 0 and the selected plays are green.

### Migrate: the format changed after a book is in the new form

The work list is the `check` findings plus the change to this skill since the book last met the
format. The book's `FORMAT` file holds the commit of this skill the book was last judged against.
The okf-book flow writes it after the gates pass, and a writer never edits it.

1. Launch `workhorse-okf-book run catch_up --params '{"services": ["<name>"]}'`. A book that is
   stale or whose `check` is red is filed. Its turn receives the skill's change since `FORMAT`.
   A book that is current and green is not filed, so a change of this skill with no `check`
   finding behind it waits for the book's next filing.
2. By hand, read that change with `git log -p <commit>.. -- library/skills/ostler/ostler-book` in
   the base library.
3. Apply each change, then close on `check` and `run`.

A numbered migration command, `ostler book migrate`, is designed and not built.

## The commands

| Command | Says |
| --- | --- |
| `ostler book check <module> [--app <root>]` | what breaks the format, and pointers that reach nothing |
| `ostler book cases <module>` | every case per element, and how each state gets there |
| `ostler book run <module> [--only NAME] [--journey NAME] [--fresh-data]` | what the app does differently |
| `ostler book missing <module> --app <root>` | source files no element names |
| `ostler book stale <module> --app <root>` | elements whose code changed since their stamp |
| `ostler book stamp <module> [ELEMENT...] --app <root> [--audited]` | writes `STAMPS` |
| `ostler book affected <module> --app <root> --since <commit>` | the journeys a change reaches |
| `ostler book explain <module> <Element>` | everything the books say of one element |
| `ostler book search <term> [--service <module>]` | elements and decisions that hold a word |
| `ostler book up` and `ostler book down` | start and stop the stack |

[references/commands.md](references/commands.md) holds every flag, output and exit code.
