# Findings, and what the book cannot see

Reached from step 7 of adding a route in [../SKILL.md](../SKILL.md), and whenever a command
reports something.

## What each command reports

| Finding | Command | Means | Fix |
| --- | --- | --- | --- |
| `<Record>: no source pointer` | check | a record or element names no source | add `source`; a finding present before your pass is the baseline, leave it |
| `record <Record>: <book> keeps <Record>, which no screen of it writes` | check | a screen book keeps the lifecycle, rules or actions of a record a backend's book stores and no screen of its own writes | take the state from the backend's book with `Needs` and delete the copy; see [screens.md](screens.md#a-record-a-backends-book-stores) |
| `interaction <Act>: <book> makes <Record> outside its screens` | check | an act with no screen, in a scene, a cell or a journey, makes a record the backend stores | ask the backend's book for the state with `Needs` instead; keep the act only for what is not a record, such as the clock or the network |
| endpoint, journey or rule not registered | check | a class exists that nothing lists | move it into its feature's folder, or in a book sorted by kind add it to `ALL` or `__all__` |
| endpoint no matrix places | check | it will be played in every state | add a column to the matrix of the record it touches |
| `journey <Journey>: it is new and states no estimate_s` | check | the journey was added on this branch and nothing says how long one play takes | give the seconds you expect, as `estimate_s`; see [play.md](play.md#the-time-a-journey-may-take) |
| module nothing imports | check | dead file | import it where it belongs, or delete it |
| `<file>:<line>: hardcodes <kind> ...` | check | a module of the book hardcodes a UUID, ULID, AWS ARN, cloud resource id, storage URI or host URL outside `Environment` | resolve environment ids with `Reference` or learn them from replies, mint unknown ids with `uuid4()`, and keep hosts inside `Environment` |
| `screen <Screen>: states no request` | check, system --check | a screen declares neither `sends` nor `sends_none` | add `sends = (request(...),)` for the requests the page makes, or set `sends_none = "<reason>"` when it sends none; see [system-links.md](system-links.md) |
| `book <module>: N asks stay at the page's own host ...` | check, system --check | screen requests have no route to a backend host | add `PageSurface.calls`, `MobileSurface.listens`, or a `Router`; see [system-links.md](system-links.md) |
| `book <module>: is disconnected from the product graph` | check, system --check | a non-standalone product book has no cross-book link to the main component | declare cross-book HTTP, gRPC, CLI, or flag links, or set `standalone = "<reason>"` on `Service`; see [system-links.md](system-links.md) |
| `calls ... on ... and no matching ... operation exists` / `links ... to ..., which cannot be loaded` / `whose operations are a different kind` | check, system --check | a declared `Request`, `RpcCall`, `Invoke`, or `Flag` target is missing or uses the wrong call type | author the missing target book or operation, fix the `book=` module or path, or switch to the matching call type (`Request`, `RpcCall`, `Invoke`); see [system-links.md](system-links.md) |
| `the book contradicts itself` | explore --seed-only | a scene or fixture arranges a record the model refuses | fix the scene's steps or the fixture, never the rule |
| `FAIL state ...` with `path:` and `rows differ` | explore --only | the model and the app disagree on one cell | compare the two lists; settle it by [which side is true](#which-side-is-true) |
| `rules never refused: N` | explore, run | a rule no reachable cell breaks | add the scene or input that breaks it, or the rule is dead |
| `declared scenes never reached` | explore, run | a scene no walk reaches | fix its `reached_by`, or the scene is wrong |
| `FAIL <Journey>` | run | a journey step disagreed | same as a cell FAIL |
| `TIMEOUT  <Journey>` | run | the journey outlived its own time limit, so it neither passed nor failed | find what the last step waited on: give it more time with `--journey-minutes`, fix the journey, or report the app; see [running.md](running.md#a-journey-that-timed-out) |
| `inputs: ... diverge as declared` | run | a declared `Diverges` held | nothing |
| `FAIL  input <Endpoint> <class>` | run | the app answered an input class other than the book predicts | fix the shape or the refusal; a class the app accepts by leniency is declared `Diverges` |
| `Declared divergences never met` | run | a `Diverges` whose class the app now refuses | the app changed or the class name did: remove or rename it |
| a gap under "what the run witnessed" | run | an answer or field no step showed | reach it with a step, or declare it `Unseen` |
| `Seen with one value only` | run | an `Enum`, `Bool` or number field every play read in one value | read it in a second value with a fixture or a scene that differs, or declare it `Unseen` |

A copy finding blocks the run once the book refers to a record of another book with `Foreign`, and is a `NOTE` before it does, so a screen book written before a book could refer to another still passes.

## Which side is true

A FAIL says the book and the app differ. [../SKILL.md](../SKILL.md#which-side-is-true) says which
side the pass holds true.

- **The app is right.** Read the source the endpoint's `source` names, then fix the model, the
  shape or the fixture. An answer that looks wrong is stated like any other: a refusal is a
  `Rule` with the app's message and status, a change is what `reduce` returns, and a refusal that
  still changes state carries `does=`. Behaviour a reader would not guess gets a `why`. An input
  class the app accepts and the shape leaves out, such as any malformed id, is a `Diverges` on
  the endpoint.
- **The intent is right and the app breaks it.** The book keeps the intent and the play stays red
  until the app is fixed.

A FAIL passes because the book or the app was corrected. A shape stays as tight, a fixture as
narrow and a journey as long as they were.

## A list answer holds a row the model does not expect

State the rule every entry keeps on `List(shape, entries=(...))`, such as `no_repeat(key)` or
`in_order(key)`, so each run judges it. Where the app is right and its list breaks the rule, the
rule is false: drop it, and state the row the app does list in the model.

## What the book declares it cannot see

- `Unseen(Endpoint, "401", Because.SHARED_GATE, "<why>")` or
  `Unseen(Endpoint, "200: path.to.field", Because.<reason>, "<why>")` in
  `Service(unseen=...)`: an answer or field no run reaches. `Because` is a closed list of what
  lies out of the book's reach. A gap the book can close by arranging a state, a caller or an
  input has no reason on the list: arrange it.

  | `Because` | Means | A typical case |
  | --- | --- | --- |
  | `SHARED_GATE` | the answer comes from a gate every endpoint shares, and another endpoint shows it | the 401 of a token check that every route runs |
  | `RUNTIME` | the runtime cannot yet send the request that draws it or read the answer | a refusal the app's router gives in plain text, which the runtime cannot read |
  | `NEVER_FILLED` | the app never fills the field for any caller | a field the openapi lists and no handler sets |
  | `OUTSIDE` | only a system outside the app sets it | a state a nightly job makes; the model's behaviour behind a route the app does not implement |
  | `NO_ACCOUNT` | no environment the book runs in provisions an account that draws it | an admin answer where no environment has an admin |
  | `TEST_HOOK` | the endpoint is a test hook only the book calls | a route that seeds data for the book |

  An outside happening, an action, a rule or a scene takes only `RUNTIME`, `OUTSIDE` or
  `NO_ACCOUNT`, and the book refuses any other.
  A list whose only entries other cells made gets an entry the book makes, through a standing
  fact the backstage arranges once and the model seeds.
- `Unseen(Ghost, Because.RUNTIME, "<why>")`: an outside happening, an action, a rule or a scene no play
  exercised. A full run lists each such element under "Stated and never played" and fails on
  the ones the book leaves undeclared. An outside happening is played when a step or a `Given` arranges it. An
  action is played when a step, a cell or an input class takes it and the model accepts. A rule is
  played when a play draws its refusal and the app agrees. A scene is played when a cell arranges it. The first move
  is to play it: a journey step, a matrix cell, an input class or a `Given`. A declaration is for what
  the book cannot cause, and it takes `RUNTIME`, `OUTSIDE` or `NO_ACCOUNT`. These four kinds take no item.
  A declaration for an element the run played is stale and fails the run.
- `Diverges(Endpoint, "<input class as the run prints it>", why="<why>")` in
  `Service(diverges=...)`: the app accepts an input class the book refuses.
- A route the app answers with 501 or leaves unimplemented gets an endpoint whose answer says
  so, and an entry when the openapi promises more.

Every why says something a reader could check. "Not covered yet" is not a why.
