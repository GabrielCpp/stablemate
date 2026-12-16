# Matrices, fixtures and journeys

Reached from steps 5 and 6 of adding a route in [../SKILL.md](../SKILL.md).

## The lifecycle matrix

One `Axes` per record, in `model/lifecycle.py`. Rows are scenes, the states a record can be
in, with a `(none)` row. Columns are actions, each aiming one call at the record in that
scene. The runtime computes each cell from the model: the next state and its changes, a
refusal, a no-op, or impossible.

```python
CHORE_SCENES = (
    Scene("(none)", "no todo is listed", lambda today: ()),
    Scene("scheduled", f"{CHORE!r} is listed with a due day on or after today",
          lambda today: (AddTodo(scheduled(today, 2, title=CHORE)),)),
)

CHORE_ACTIONS = {
    "add": lambda m: AddTodo(todo(CHORE)),
    "read": _on_chore(lambda m, c: ReadTodo(c)),
    "update, by a colleague": _on_chore(lambda m, c: UpdateTodo(c.set(title="Mine now"), by=COLLEAGUE)),
}

MATRICES = (
    Axes[TodoApp]("chore", TODAY, CHORE_SCENES, CHORE_ACTIONS, chore_status,
                  state_of=lambda m, t: t.status(m.today), entities=lambda m: m.todos),
)
```

- `Scene(name, when, reached_by)`. `when` says how a reader tells the scene apart.
  `reached_by(today)` returns the steps that bring the app there from nothing, using the
  standing actors. The steps create every record the scene needs. A step that needs what an
  earlier step's answer issued names that step's fixture, never its id. Where a step must
  read an id, `reached_by` is a generator that yields each step, so each step is built after
  the one before it played.
- An action is `model -> call`. A helper such as `_on_chore` finds the record in the model
  and builds the call on `Fixture.of(record)`, or returns `Impossible("<why>")` where the pair
  cannot occur.
- An action that names a fixed record, such as a fixture's default id, aims past every scene
  that arranged a different one. `ostler book check` fails a scene where a caller's call is
  refused exactly as on a fresh model while the same caller's call reads the record in another
  scene, and a scene where every cell is refused that way. Build the call from the record the
  model holds, as read, with one field changed, so a full-replace call keeps what the scene
  stored.
- `told_apart(model)` names the scene the model is in. `state_of(model, entity)` names the
  scene of one entity, and `entities(model)` lists them; both are left out where the record is
  the app itself.
- A move no caller makes, such as time passing, is a column whose name starts with `on:`.
- A cell's scope is the part of the state the matrices naming its endpoint care about, so a
  column added to the right matrix keeps the walk small. An endpoint no matrix names is
  played in every state of the app, which multiplies the replay.

## Fixtures

A fixture is what a caller sends, a `@dataclass(eq=False)` subclass of `Fixture` in
the `fixtures.py` of the lowest folder that holds its users. It is not the record: it has no id until the app answers.

- One base factory per fixture and variants that fill one thing in and pass the rest
  through, so a journey composes what it needs in one line:
  `scheduled(today, 2, title="Call the plumber", assignee="ana")`.
- `fixture.set(**fields)` changes the caller's picture in place: the thing moved on.
  `fixture.but(**fields)` is one attempt that leaves the fixture as it was, for a call that
  may be refused.
- `Fixture.of(record)` builds the fixture that stands for a stored record.
- A fixture for a path with a query carries the query's fields beside the path's.
- `examples(state, by)` is a classmethod a fixture overrides when `explore` cannot derive
  bodies on its own, such as a body that must name records the state holds.
- In a book sorted by kind, every factory and variant is listed in `fixtures/__init__.py`'s `__all__`.

## Fields read in one value

A field the app passes through unchanged, read in one value, proves nothing, because an app that forces it to a constant answers the same. A journey or a matrix reads each `Enum`, `Bool` and number field of an answer in at least two values, with a fixture or a scene that differs. Start with the fixtures: a second record whose values differ from the first closes most of the list at once. The run lists the fields it saw with one value only under `Seen with one value only`. The list never turns the run red.

## Journeys

A journey is a story a user lives through, one class each, in the `journeys.py` of the lowest folder that
holds every feature it walks through. The docstring tells the story in plain words; the steps follow
it.

```python
class AWeekOfChores(Journey):
    """Ana writes down three chores, hands one to Bo, finishes one, and looks at what is left."""

    def steps(self, today: date):
        milk = scheduled(today, 1, title="Buy milk", assignee="ana")
        yield AddTodo(milk, by=ANA)
        yield RemoveTodo(milk, by=ANA)
        yield Listed()
```

A step is an endpoint call, or a claim:

- `Listed(*fixtures)`: these rows, in this order, among what the journey made. Rows the app
  held before the journey began are taken out first. `Listed()` claims nothing the journey
  made is still listed.
- `Same(first, again)`: two calls answered the same.
- `Relates("<claim>", (a, b), fn)`: `fn(a, b)` returns None when the claim holds, or what was
  seen instead.
- `Check("<claim>", probe)`: a claim about the surface itself; `probe(surface)` returns None
  or what was seen.

`given = (Given(call, undo=call),)` arranges a mode before the steps and undoes it after.
`alone = True` makes the journey run with nothing else beside it; give it only to a journey
that changes the whole app's mode. A journey every route of the batch reaches is better than
one journey per route: it is the story a reviewer reads.

`estimate_s = 40` is the author's guess, in seconds, of the time one play of the journey takes.
State it on every new journey. The journey may play for three times that guess until it passes
once on the machine. After that the times of its own passes set its limit, and the guess is no
longer read. [play.md](play.md#the-time-a-journey-may-take) holds the whole rule.

A paged list is played past its first page. Where a list takes a page size and a token, one
journey creates a few records under a minted name no other journey uses, asks for a page of
one record, and follows the token to the last page. A page of one reaches a second page on
any seed, so the claim does not depend on how much data the stack holds. A name of its own
makes the last page the last: under a name other journeys share, their records follow. The
steps state which record each page holds, and the typed `Token` states that the last page
carries none.
