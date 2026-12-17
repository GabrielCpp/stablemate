# The words of a book

Every word a book file imports from `ostler.book`, with its parameters, and what `check`
refuses. A word missing here does not exist, and a book that imports it fails to load.

## Contents

- [The front of a book](#the-front-of-a-book)
- [Fields and records](#fields-and-records)
- [State](#state)
- [Business](#business)
- [Surface](#surface)
- [Declarations](#declarations)
- [Outcomes](#outcomes)
- [Proving](#proving)
- [Values a run supplies](#values-a-run-supplies)
- [What check refuses](#what-check-refuses)

## The front of a book

`Service(name, *, about, app=None, documentation=(), entries=(), ignore=())` sits in
`service.py` as `service = Service(...)`.

- `about` is one sentence of what the service does. Its presence marks the new form.
- `app` names the service's folder in the code repository. `documentation` lists the vendor's
  documentation addresses. A book gives exactly one of the two.
- `entries` lists each way in, as `Entry(name, kind, *, address)`. `kind` is `"http"`, `"page"`,
  `"command"` or `"event"`. `address` is a service or a queue named in `stack/stack.yml`, and
  `check` refuses one the stack does not publish.
- `ignore` lists file patterns the book leaves out on purpose, such as generated code. `missing`
  counts them under "Left out by the book".

## Fields and records

- `Field(type, *, required=True, least=None, most=None, one_of=())`: one value a record or a
  request carries.
- `Opaque(type=str, *, why="")`: a value the book cannot predict, as a clock reading or a
  signature. `why` says so.
- `Listed(of, *, order=None, newest_first=False, most=None)`: a list in an answer.
- `Record`: a class whose attributes are fields. `read_by = "ReadEvents"` names the operation
  that shows it. `unique = (("key", "person"),)` names the fields no two records share.

A record is compared on the fields both sides know. A field nobody learned yet raises, so a
step never reads a value the app has not given.

## State

`State` says one thing the service keeps, in the product's words.

- `where`: where it is kept. A `Resource` of the infrastructure, an element of a vendor's book,
  `InMemory(program)` for a copy in one program's memory, or `InBrowser("the page")`.
- `each`: the `Record` it holds, when it holds records.
- `copy_of`: the element it copies, for a cache or a mirror.
- `permitted`: every condition it can be in, the normal one first.
- `starts`: the condition it starts in, when that is not the first.

Only an action reads a state, through `From`, and only an action moves it, through `Writes`.

## Business

`Action` is one thing the service decides.

- Declarations and `result`, as below, for what it decides.
- `takes = {"name": Record.field}`: what a caller hands it.
- `rules = (WrongPassword,)`: the rules that refuse it.
- `change(self, records, asked)`: how it moves the records. `records` offers `all`, `get`,
  `add`, `update` and `remove`, and each change returns a new `Records`. A vendor's action
  uses it, because its book has no code to read.

`Rule` refuses a request. `message` is the text the caller sees.
`broken(self, records, asked)` returns true when the rule refuses.

## Surface

Every surface element is asked for with `.by(actor, **sends)`, and `by = actor` on the class
names who normally asks.

**Operations** share `takes`, `does`, `answers`, `calls` and `needs`.

- `takes`: the main part of what the caller sends, each value tied to a field or a declaration.
  On the web that is the path, the query and the body. In gRPC it is the request message, under
  its proto field names.
- `does`: the action a vendor's operation runs. A service's own operation uses `From` instead.
- `answers`: a vendor's answers, as `(Answer(200, token), Answer(403, refuses=WrongPassword))`.
- `calls`: the calls it makes to vendors on the way, as `Call` values.
- `needs = (Grant(CompanyBus, "put events"),)`: what the infrastructure must allow it.

The kinds:

- `Endpoint`: `route = "GET /api/events"`. Braces in the route take their value from `takes`.
  GET, HEAD and DELETE send the rest of `takes` in the query, and other methods send it as a
  JSON body. `headers = {"Authorization": CheckSignIn.token}` names what travels beside the
  request. An `Authorization` header sends `Bearer <proof>` of the account that asks.
- `Rpc`: `method = "tickets.v1.Tickets/CreateTicket"`. `metadata` holds what travels beside
  the request message, with lower-case keys, and `authorization` sends `Bearer <proof>`.
  `streaming` is `"server"`, `"client"` or `"both"`. A play sends the given fields as one
  message and reads every message a stream sends back. The play sends each call through
  `grpcurl`, which reads the service's description by reflection, so a book holds no
  generated code. The service must offer reflection.
- `Heard`: a message the service takes. `message` is its pattern, `comes_from` the queue
  resource, `failed` where a failed message goes, `within` how soon it is handled.
- `Command`: `typed = "evctl send"`, the words a person types. A declaration named `words`
  holds the extra words. `Option` and `Setting` declare options and environment variables.
- `Screen`: `path`, `others_see` (the screen a person who may not see it gets), `reads` (the
  vendor calls the page makes). Each `Part(role, name=None, *, lists=None, when=None, inside="")`
  is one thing a person sees, by its accessible role and name. `inside` names the part that
  holds it. `when=Unreachable(dependency)` marks a part that shows when a vendor is cut off.
- `Interaction`: what a person does on a screen. `on` is the screen, `touches` the parts,
  `sends` the request it makes, `leads_to` the screen after.

**Around the service** (see [surroundings.md](surroundings.md)):

- `Actor(role, *, about="", made_by=None, signs_in=None, told=None)`.
- `Dependency(book, *, settings=(), stood_in_by=None)`. An attribute of it names an element of
  that book, as `auth0.SignInWithPassword`.
- `Call(dependency, operation, *, sends=None, refused=None)`. `refused` maps `Unreachable` or a
  status to the `Answer` the service gives then.
- `Flag(name, *, turned_by)`.
- `Resource`: `kind`, `runs`, `sends_to = {"delivered": ViewerHandler}`, `allows = (Grant(...),)`.
- `Grant(who, *may)`.

## Declarations

Each declaration is a class attribute. Its name is a parameter of `result`.

| Word | Values | Ties |
| --- | --- | --- |
| `OneOf("good", "missing", ...)` | the names given, the first normal | `of=`, `alone=`, `code=` |
| `Group(...)` | as `OneOf` | `of=`, `alone=`, `code=` |
| `Text(*, longest=None)` | `given`, `empty`, and `longest`, `too long` with a limit | `of=`, `alone=`, `code=` |
| `Whole(*, least, most)` | `given`, `too low`, `too high`, `not a number` | `of=`, `alone=`, `code=` |
| `Matches(Record.field, *, default=None)` | the default, `in the list`, `only past the cut`, `nowhere` | linked by the field, `code=` |
| `Newest(State, *lost, most)` | `some`, `none`, the limit, the limit plus one with the oldest cut, then each lost | linked by the state, `code=` |
| `Option(typed, group=None, *, default=None)` | the group's values, `missing`, `empty` | `of=`, `code=` |
| `Setting(typed, group=None, *, default=None)` | as `Option`, for an environment variable | `of=`, `code=` |
| `From(element, *lost)` | a state's permitted conditions, or `answered` for an operation, or the names an action gives, then each lost | linked by the element, `code=` |

A value from `From` compares equal to its name and carries the fields its element gave, as
`read.events` or `answer.code`. A lost name is an outage. Its cases are listed as "described,
not tested directly".

## Outcomes

| Word | Says |
| --- | --- |
| `Answer(code, shape=None, *, when=None, refuses=None, stays_open=False, headers={}, metadata={}, **fields)` | what a caller gets: an HTTP status, a gRPC status word such as `"NOT_FOUND"` or an exit code, a text, and named fields. `fields` are the body or the reply message. `headers` and `metadata` name what came back beside them, and a play reads only the ones named |
| `Shows(*parts, **fields)` | the parts a person then sees |
| `GoesTo(Screen)` | another screen opens |
| `Gives(name, **fields)` | what an action hands up, by name |
| `Writes(State, "condition")` | a state moves to one of its permitted conditions |
| `Sends(element)` | a message or a call leaves for another element |
| `Logs("line")` | a line in the program's log |
| `Nothing("why")` | nothing changes and nobody is told |
| `Impossible("why")` | these values never meet |

## Proving

- `@fixture(Record)` on a generator function: its sentence says what it makes. It yields
  requests and other fixtures, and returns the record. Its parameters carry defaults.
- `Journey` with `steps(self)`: what a person lives through, as a generator of steps.
- `Promise` with `kind` and `steps(self)`. `kind` is `always`, `repeated`, `lasting`,
  `arriving` or `timed`.
- `until(request, shows, *, within)`: ask again until `shows(answer)` holds.
- `restart(entry)`: restart the program behind an entry.
- `Unseen(of, why, *, proven_in=None)`: written at module level, it says no play can see one
  answer, rule or part, why, and which test proves it instead.

## Values a run supplies

- `secret(name=None)`: a secret the stack generates under that name. With no name, a fresh one.
- `address(entry, path="")`: the address of an entry of the running stack.
- `unique("person-{}@example.com")`: a value new on each play.

## What check refuses

- An element with no sentence.
- An element with no `source`, except a `Record`, `State`, `Journey` or `Promise`.
- A link to an element no book holds.
- An operation under no entry of `service.py`.
- A declaration linked to nothing: "name what it follows with `of`, or say why with `alone`".
- A declaration with no `code=`, except in a vendor's book.
- Cases that fail to build.
- A state with no `where`, an empty `permitted`, or a `starts` it does not permit.
- A surface that takes `From` a state: "a surface takes an action, and the action takes the
  state".
- A `takes` that names a declaration no element below declares.
- A `takes` that holds `Authorization`: it travels in `headers` or `metadata`.
- An `Endpoint` with `metadata`, or an `Rpc` with `headers`.
- An `Rpc` whose `method` is not `package.Service/Method`, a `streaming` other than
  server, client or both, or a metadata key that is not in lower case.
- A decision whose `elements:` names an unknown element.
- An entry address the stack does not publish.
- With `--app`: a `source` or `code` pointer that reaches no file or symbol.

A load error stops the book before `check` runs: a `result` whose parameters differ from the
declarations, two elements of one name, or a `takes` value that is no field.
