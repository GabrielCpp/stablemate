# Screen books

Reached from [../SKILL.md](../SKILL.md) when the service is a web app. A screen book has the
same model, matrices and journeys as an HTTP book. Where the HTTP book declares an `Endpoint`
per call, a screen book declares a `Screen` per page and an `Interaction` per thing a user
does on it. The runtime drives a headless Chromium through Playwright, which comes with the
`qa` extra of ostler; `playwright install chromium` fetches the browser once.

## A screen

One `Screen` subclass per page, form or dialog, each in the `screen.py` of its feature's folder under `systems/`. Its
components are class attributes. A component is found as a user finds it, by role and
accessible name, so the app needs no test ids. Declare `None` for the id. The service declares
its `languages`, and a label gives one text per declared language by name. A bare string is a
label that reads the same in every language, so an app with one language writes bare strings
and `languages=("en",)`.

```python
from ostler.book import Screen, T, request
from ostler.book.screen import Button, Field, Select, Text

class AddForm(Screen):
    api = "/todos"
    source = ("web/add_form.tsx",)
    sends = (request("POST", "/todos"),)
    root = Text("add-form", does="the form element")
    name = T(en="Add a todo", fr="Ajouter une tâche")
    title = Field(None, T(en="Title", fr="Titre"))
    save = Button(None, T(en="Save", fr="Enregistrer"))
```

```python
Heading("#pane h2", "Settings")
```

| Factory | Found as |
| --- | --- |
| `Field`, `TextArea`, `DateField` | role `textbox` named by the label |
| `Select` | role `combobox`. A native select or a popup of options (a combobox that opens a `listbox` of `option` entries), driven the same way. A fixed list of choices goes in `options=(...)`, as labels. A list filled from data states what it holds with `lists=` |
| `Form` | role `form`, `group` or `region` by its accessible name. A form the page draws from data states its fields with `lists=`, each entry a name and a role |
| `Button`, `Check`, `Heading`, `MenuItem`, `Link`, `Option`, `Tab` | the role of the same name |
| `Image` | role `img` named by its alternative text |
| `Group` | role `group` by its accessible name, such as a tile or a card that gathers content |
| `Radios` | role `radiogroup` by its accessible name, its radios' names in `options=(...)` |
| `Banner`, `Spinner` | role `alert`, `progressbar` |
| `Text` | by its text, or by `data-testid` when it has an id |

Import the factories from `ostler.book.screen`: `Field` and `Select` there are not the HTTP
names `ostler.book` exports. A component with neither id nor label is a `BookError` where it
is declared. A component with an id is found by `data-testid`; use it only where the app has
no accessible name to offer, such as a row's cells. `root` scopes every component of the
screen to one element, so two forms with a `Save` do not collide. `per_row=True` marks a
component that repeats in each row of a list.

A screen also declares what the page does: `stored` values, `phases` (what is shown, hidden
or disabled, and why) and `transitions` between them. `describe(lang)` prints all of it in
one language. `check` builds it in each declared language and refuses a label that misses
one or names an undeclared one.

## A screen that changes with its state

A phase with `when` is a claim the run checks. Each time a step lands on the screen and the
condition holds, the run waits for every component in `shows` to appear, every one in `hides`
to go, every one in `disabled` to be disabled, and every state in `states` to read as stated.
A phase without `when` only describes the page, and the run judges nothing from it.

```python
from ostler.book import Condition, Is, Viewport
from ostler.book.screen import EXPANDED, Aspect, Button, MenuItem, Phase

PHONE = Viewport("phone", 390, 844)

def closed(model, by) -> bool:
    """the menu is closed"""
    return not model.menu_open

class Nav(Screen):
    menu = Button(None, "Open navigation menu")
    reports = MenuItem(None, "Reports")
    phases = (
        Phase("menu closed on a phone", shows=(menu,), hides=(reports,),
              states=(Is(menu, EXPANDED, "false"),),
              when=Condition("the page is on a phone and the menu is closed", holds=closed, viewport=PHONE)),
    )
```

- **`Condition(says, holds=None, viewport=None)`** says when the phase holds, in the product's
  words. `holds(model, by)` reads the model and the person looking, as `Lists.always` does.
  `viewport` holds only when the step played at that size, and a condition with no viewport
  holds at every size, the phone's included. Each part given must hold.
- **`Viewport(name, width, height)`** is a page size. An interaction plays at the size its class
  states in `viewport = PHONE`, and every step without one plays at the browser's own size,
  1280 by 720. The page is laid out again before the step, so a component the app shows only
  below a breakpoint is found there.
- **`Is(component, aspect, value)`** claims a component is in a state. `value` is the text the
  run reads, or a function of the model and the person looking that returns it, with a
  docstring that says what it reads.
- **`Aspect(name, attribute)`** is a state the book names. `attribute` is the attribute the run
  reads, so `Aspect("collapsed", "aria-expanded")` or `Aspect("current", "aria-current")` need no
  runtime change. The book ships `EXPANDED` (`aria-expanded`), `INVALID` (`aria-invalid`),
  `CHECKED`, which reads whether a check is ticked as `true` or `false`, and `PICKED`, which reads
  the option a select shows or the name of the radio a `Radios` has checked. An aspect with no
  attribute and another name is a `BookError` where it is declared.

A phase that claims `states` and gives no `when` is a `BookError`. A condition whose `holds`
raises fails the step as "the book contradicts itself". A part that does not read as stated
fails the step with `<Screen> <phase>: <what the page showed>`. Visible and disabled are not
aspects: claim them with `shows`, `hides` and `disabled`.

## Moving between screens

A book states how a person gets from one screen to the next in three facts, so the book answers
"what do I do to reach this screen" with no app running.

- `first = True` on a screen a person can open directly: by its address on the web, at launch on a
  phone. A book may hold several, and a book with screens needs one.
- `leads_to = <Screen>` on an interaction names the screen the person is on once the act went
  through. `screen` stays the screen the act happens on, and an interaction with no `leads_to`
  leaves the person on it. An interaction with no `screen` and a `leads_to` makes its target a
  screen a person can arrive on from outside, such as a deep link.
- `inside = <Screen>` on a screen that has no address of its own (a dialog, a form inside a list
  page), with `shown_in = <phase>` when the host has a phase in which it is shown. A hosted screen is
  reached when its host is.

```python
class GoToAssign(Interaction[None]):
    screen = Home
    leads_to = Assign
    does = "follows the Assign link"

class RemoveDialog(Screen):
    inside = ListPage
    shown_in = ready
```

`check` refuses a `leads_to` or `inside` that names no screen of the book, a screen inside itself,
a `shown_in` that is not a phase of the host, a `shown_in` with no `inside`, and a book with
screens and no `first`. It tells, and does not block, of a screen no walk from a first screen
reaches, and of a screen an interaction leads to that states neither `route` nor `root`, so an
arrival on it could not be recognised.

The play checks these facts on the surface after each act the app took. A stated `leads_to` is
waited for, by the browser's own wait, and a miss fails the step with "the act did not land on
<Screen>". An act that states no `leads_to`, or that the model refused, must leave the person on its
`screen`. One that does not still passes, and the run ends with a line that lists each such
interaction once: state its `leads_to`. A screen is recognised by its `route` (the path of the
address, with `[id]`, `{id}`, `:id` or `$id` for one segment, a trailing slash and the query
ignored) and by its `root` when it states both, so give screens that share a route each its own
`root`. A screen inside another is recognised by its own `root`, or by its host's. A screen with
neither `route` nor `root` cannot be recognised, and the play checks nothing for it. A phone
recognises a screen by its `root` alone.

```bash
ostler book explain services.web RemoveDialog      # reached by, hosted by and phase, from an entry: A then B
ostler book explain services.web AddTodo           # the way to its screen, leads to or stays on
ostler book explain services.web ListPage.edit     # the component, the phases that show or hide it, the way there
ostler book search remove                          # each hit adds: on <Screen>, reached by <A> then <B>
```

## A list filled from data

```python
from ostler.book import request
from ostler.book.screen import Lists, Select

def by_name(users):
    """the users received, by name"""
    return sorted(u["name"] for u in users)

def owners(model, by):
    """everyone a todo the list holds is assigned to"""
    return sorted({t.assignee for t in model.todos if t.assignee})

def not_me(model, by):
    """the person looking"""
    return [by.handle]

assignee = Select("list-assignee", ASSIGNEE, "filters by owner",
                  lists=Lists(head=(ANYONE,), given=request("GET", "/users"), derived=by_name,
                              always=owners, never=not_me))
```

The run judges the list when a journey picks in it or reads it with `labels(component)`: it reads
the labels the select shows and compares them with the `head` labels followed by `derived` applied to the last answer the page
received to `given`. `derived(body, url)` may take the URL of the request answered as a second
argument, the page's URL for `handed`, and `''` for `asked`. A difference fails the step and the
note names both orders and the request. The report names the lists a pick judged, the stated ones no pick reached and the selects nobody stated.

`always` names who must be offered and `never` who must not, each a read of the model for the
person looking, taken before the step. Entries neither names are ignored, so the claim holds
on an environment that keeps other people's records. A derivation follows the data the page
was given, and these two do not, so a list a backend fills wrongly needs them. A list may
state any of the three claims alone.

A picker whose choices come from data the book cannot compare, such as the sites of the signed-in
account on a shared environment, states why instead of a list:
`Select(None, SITE, "which site the page shows", unlisted="the sites of the signed-in account")`.
The run judges no list in it, and a journey may still pick in it. A select states its options, its list, its shape or
`unlisted`, and never `unlisted` with another.

`entries=(in_order(), no_repeat())` states rules every entry holds whatever records the list
holds, so they hold on a shared environment. `in_order(key)` and `no_repeat(key)` take no key
(the entry itself), a function, or a dotted path read from a dict entry. A rule is any function
from the entries to what breaks it, with a docstring whose first line `describe`, `search` and
`explain` print. `entries` takes a tuple, not one rule. At each pick the run judges each rule
over the entries after the `head`, native select or popup alike, and a break names the list,
the rule and the entries.

Read the claims from the code that builds the list. A sort (`sort`, `toSorted`, `orderBy`, an
`ORDER BY` the app's own endpoint runs) is `in_order(key)`, with the key the sort reads. A dedup
(a `Set`, `uniqBy`, a `filter` that keeps the first index of a value) is `no_repeat(key)`. A default
selection, an initial value bound to the control or an option marked `selected`, is `picked`.

`picked=ANYONE` states the entry the list has selected before a person picks, as a label or a
function of the model and the person looking, with a docstring. The run judges it on the first
pick in that list after the page loads, reading the selected option (in a popup, the option
marked `aria-selected`, else the button's own text). A list of an edit form that starts on the
record's own value states no `picked`. The report adds, per read list, the claims a pick judged.

`check` notes, and does not fail on, each select that states a shape and says nothing about its
list. A select with no shape and no claim stays a finding that blocks the run.

A SvelteKit app renders some lists from data its server loaded and fetches others in the browser
through its own endpoints. Tell them apart in the source. A list filled from the `data` of a
`+page.server.js` or `+page.server.ts` load (or a `+layout.server` one) is `given=handed(route)`,
the route spelled as its folders spell it, `/tickets/[id]` for `src/routes/tickets/[id]`. A list
filled by a `fetch` in a `.svelte` file, or by a call to the app's own `/api` routes
(`+server.js`), is `given=request(method, path)`. A `+page.js` or `+page.ts` universal load is not
handed: the server answers `__data.json` for server loads only and skips a node that has none, so
name the `fetch` the universal load makes with `request`. A step that submits a form action of the
page (`export const actions`, a `<form method="POST">`) waits on `action(route, name)`. `derived`
takes the data the page was handed, a dictionary as the page's `data` prop sees it.

```python
from ostler.book import handed

def handed_by_name(data):
    """the users the page was handed, by name"""
    return sorted(u["name"] for u in data["users"])

owner = Select("owner", OWNER, "who the todo is for", lists=Lists(given=handed("/"), derived=handed_by_name))
```

At the pick the run asks the app's server for `<path>/__data.json` again, in the browser's own
session, decodes it and compares as above. A page whose path is not on the route fails the pick
and the note names both. A list the browser fetches through the app's gateway keeps
`given=request(...)`.

A list can also be asked of a backend through its book: `given=asked(ListTodos)` names an endpoint
class of another book under the root. Before each step on the screen the run sends that call as the
person taking the step, through the owner's surface, and derives the list from the answer exactly
as from a received one. A call built with no input must be enough. An owner with no book, a refusal
or a call that cannot be built is a fault on the list that names the call and why. `asked` works
on the web too, and on a phone it is the fallback where the app cannot be pointed at a port ostler
holds. A phone book that runs the app against a fixed host port declares `listens` (below), and its
lists read the app's own request with `request(...)`. A list on a phone screen without `listens`
states `given=asked(<Endpoint>)`: find the call the app's client code makes to fill the list (the
repository or API client the screen's state reads), then take the `Endpoint` of the backend's book
that declares that route. Find it with `ostler book search <path>` over the root. A backend that
answers a moment after the page got its data gives the same data only for a list that changes
slowly (A6): a busy shared list keeps `always`, `never` and `entries`.

## A form drawn from data

A form the page draws from data is a list whose entries are its fields. Each entry is a pair of
the field's accessible name and its ARIA role, and the role is the field's kind: `textbox`,
`spinbutton`, `combobox`, `checkbox`, `radiogroup`, `switch`, `slider` or `listbox`.

```python
from ostler.book import Form, T, no_repeat, request
from ostler.book.screen import Lists

ROLE = {"text": "textbox", "number": "spinbutton", "choice": "combobox", "flag": "checkbox"}

def definition_fields(answer):
    """each field of the details form, with its label and kind, in the definition's order"""
    return [(field["label"], ROLE[field["type"]]) for field in answer["fields"]]

fields = Lists(given=request("GET", "/definition"), derived=definition_fields, entries=(no_repeat(),))
details = Form("details-form", T(en="Details", fr="Détails"), "the fields drawn from the definition", lists=fields)
```

`Form(id, label, does, lists=Lists(given=..., derived=...))` is found by role `form`, `group` or
`region` with its accessible name, or by its id. A form with no accessible name is found, with no id,
by the heading it holds or by the name of its submit button, and a form with an id and no accessible
name is a finding of the label check: give it `aria-label` or `aria-labelledby`. `derived` returns the pairs in the order the page
draws them. Read the role of each pair from the code that renders each field kind.

A step reads the form with `browser.fields(Screen.form)` when a journey shows it. A difference
fails the step, and the note names both sequences. A control with no accessible name is a fault of
its own. `entries` rules judge the names, and `of_pairs(rule)` hands a rule the pairs of name and
role instead. `always` and `never` judge the names. The report lists a `Form` like a
select.

## A record a backend's book stores

A screen shows records a backend stores. The backend's book states how such a record is made and
moved, so a screen book never performs the backend's calls and never writes SQL, API calls or
scripts to make one. It names the record and the state it needs, and the owner's book arranges it.
Read no source outside the screen app: the owner's book is the only view of the backend
(`ostler book search`, `ostler book explain services.<owner> <Class>`).

```python
from datetime import date

from ostler.book import Create, Foreign, Transaction, View

from ..api.model.todo import TodoRecord as Stored
from .model.todo import TodoRecord

def take(state, ident, view: View):
    due = view["due_on"]
    return Transaction(Create(state.todos, TodoRecord(ident, view["title"], None, date.fromisoformat(due) if due else None, view["assignee"])))

TODO = Foreign(Stored, owner="services.api", reads=("title", "due_on", "assignee"), takes=take)
```

`reads` lists the fields of the owner's view of the record that the screen shows, and no more. The
owner's view is the row its model lists for the record. `check` fails a read field the view lacks.
`take` is the screen book's own words for the record: from the screen's model, the id the owner's
app issued and the `View`, it builds the transaction that puts the record in the screen's own model.
A read of a field outside `reads` fails. The screen keeps its own record type for what its forms also
write, so `take` builds that type.

A scene or a journey starts from the need:

```python
Scene("overdue", "a todo is listed with a due day before today", lambda today: (Needs(TODO, "overdue"),))

class TheDayPasses(Journey):
    chore = Needs(TODO, "overdue")
    given = (chore,)

    def steps(self, today):
        gate = Todo.of(self.chore.record, id=self.chore.id)
```

The run asks the owner's book to reach the state on a fresh record against the owner's app, then
hands the screen the id, takes the read fields into the screen's model, moves the screen model's day to
the owner's day and opens the page again. `today` in `steps` is that day. Never move the clock in a
screen scene to make a todo overdue: the owner's scene says how. A walk with no app arranges the
owner's model alone and takes the record in the same way, so a scene that starts from a need reaches
the same state on the model.

A surface that finds a row by the id it learned when it saved the record also finds a row it never
saved by the id the owner issued, which is the row's own id on the page.

### The person the page plays as

A page shows what its signed-in person may see, so a need names the person the record belongs to,
from the owner's cast, and the service names the person its pages play as when no need does:

```python
from ..api.people import ANA

Needs(TODO, "overdue", ANA)

service = Service[TodoApp](..., person=Person("services.api", ANA))
```

The owner's book gives the person a scene of that state in which the person takes part, and the owner's
surface offers `account(actor)`, the new account of that person: what a person types to sign in, as the
owner's service holds it now. A `fresh=` person gets a new account for each world, so a journey or a cell
counts on no empty list and on no record it did not ask for. Never mint a person, make a record or wipe the
owner's store in the screen book. A need whose scene the person takes no part in fails the check, and the
finding names the scene's actors.

Write the sign-in in the screen's surface as the hook `sign_in(account)`, which receives the owner's
account, or `None` to sign out. The run calls it with the owner's account before a step whose person
differs from the one the page plays as, and opens the page again after it. A journey whose needs name
one person plays its steps as that person. A journey that needs a record is `alone = True`: the owner
starts its world from nothing, which ends the world of the journeys before it.

An interaction that creates or edits the record through a form keeps its action, rules and record in the
screen book. Only the state the screen starts from comes from the owner.

`check` names a screen book that keeps the lifecycle, rules or actions of a record that a backend's book
stores and none of its own screens writes, and an act with no screen that makes such a record in a scene, a
cell or a journey. The finding names the record and the owner's book. The fix is the same for both: delete
the copy and the act, and write `Needs(<RECORD>, "<state>")`.

## An interaction

One `Interaction` per act, naming its screen, the action it carries on the model and a line on
how the surface performs it.

```python
class AddTodo(Interaction[Todo]):
    screen = AddForm
    source = ("web/add_form.tsx",)
    does = "fills the add form and presses Save"
    carries = Add
```

An interaction that belongs to no screen names no source.

A change that reaches the app from outside its screens, such as the clock moving or the
network dropping, is an interaction with no `screen`. The fixture it takes is what the user
types or picks, never the record: the app mints the id and the surface learns it.

## A journey

A journey is the same class as in an HTTP book, and its steps are interactions. `lang = "fr"`
opens the app in French for that journey. With no `lang`, the journey plays in the first
language the service declares. A `Check` step runs a probe the surface offers for
what no row shows: a button disabled while saving, a label in the wrong language.

## The surface

Subclass `PageSurface` and write only what is the app's own. It gives the book `start`,
`stop`, `set_lang`, `reset`, `strays`, `wrong_labels` and `disabled`. The book writes:

- `restore()`: put the app behind the page back to its first state, through its test hooks.
- `open()`: open the first screen and wait until it shows what it fetched.
- `perform(step)`: one branch per interaction, returning `Done(rows)` or a `Refusal`.
- `rows()`: read the list the page shows into the model's row type.

A surface that needs a regional browser locale sets `locales = {"fr": "fr-CA"}` once. With no
entry the browser locale is the language name itself.

An app built with fixed addresses, such as a sign-in that only returns to `http://localhost:5173`,
answers on other ports in a run's own copy of the stack. Open it at the address it was built for,
and let `drive` say where each one answers:

```python
def drive(self, environment, lang):
    return Browser("http://localhost:5173", lang, built_for={
        "http://localhost:5173": environment.address("web"),
        "https://login.localhost:18443": environment.address("login"),
    })
```

Everything else goes through `self.browser`:

| Call | Does |
| --- | --- |
| `fill(component, value, within)` | types, or picks in a select, native or a popup; `CannotReach` when the select does not offer it |
| `press`, `text`, `value`, `offered`, `disabled`, `visible` | click, read, read an input, list a select's options (`offered` works on a native select and on a popup) |
| `wait_for(component, state, within)` | waits for `visible`, `hidden`, `attached` or `detached` |
| `locate(component, row)`, `in_row(row, component)` | the component, or the one in the row that holds the text |
| `answered(*matchers)` | runs the body, then waits for the first answer one of them matches |
| `sent`, `holding` | waits for a request to leave, or keeps it from reaching the server |
| `set_offline(bool)` | the browser loses or regains the network |
| `resize(viewport)` | lays the page out at a `Viewport`, or at the browser's own size for `None` |
| `read(component, aspect, within)`, `holds(component, aspect, value, within)` | reads a component's state, or waits until it reads `value` and returns what it read when it never does |

Match requests with `request(method, path, **query)`, `answer(...)` and `refusal(...)`. A `{id}` in
the path stands for one segment, as in `request("PATCH", "/projects/{id}/variants")`. A form
action of a SvelteKit page is `action(route, name)`, which matches the answer to `POST /?/add` for
`action("/", "add")`, to wait on with `answered`.

A surface waits on events, never on time: a request leaving, an answer arriving, a component
appearing, the rows an answer carries showing on screen. A book has no sleep, timer or timeout.
Wrap each act in `answered`, then wait for the page to show what the answer holds.

A surface keeps, for each record it saved, what the row shows now, so a later edit or remove
finds the row by the id the app gave it and not by its text, which two rows may share.

## How the run judges a screen

Each step runs on the model and in the page, and the rows the page then shows are compared
with the model's. A refusal is the message the page shows, so the model's rule carries the
app's words. After each step the runtime fails the step if the page sent a request under `api`
that no screen's `sends` declares. With `api = "/api"` that judges the app's gateway endpoints. The data
handed with a page and the form actions are not under it, so they are never strays. Only a request to a
host the environment declares is judged. A call to a third party, such as an error reporter's
`/api/<project>/envelope/`, is never a stray and no screen declares it. When the step lands on a
screen, each phase whose `when` holds is judged as [a screen that changes with its
state](#a-screen-that-changes-with-its-state) says. `check` builds every screen in each declared language and every
interaction. `run` plays the journeys, then the lifecycle cells.

A web run records a video of each journey and each cell arrangement under `<out>/videos`. It keeps
every video. The run lists each failed or known step with the video path and the offset to seek to.

## A page's request that fails or comes back empty

What a screen shows when its own request fails, or returns an empty list, is a decision the book states as state. A `PageAnswers` step makes the page's request come back with a status and a body, whatever the server holds. A body of `"[]"` is a list that came back empty.

```python
from ostler.book import Scene, request
from ostler.book.dependencies import PageAnswers

TODOS = request("GET", "/api/todos")

Scene("list fails", "the todo list request fails",
      lambda today: (PageAnswers(TODOS, status=500),))
```

A scene reaches the state by listing the step in `reached_by`, and a journey takes it as a step. The model holds the answer, and a phase condition reads it with `model.page_answer(TODOS)`, which gives the status and body or `None`. The condition then claims what the person sees, such as the error message in `shows` and the list in `hides`.

The web surface answers the request in the browser, so the server never sees it. When the page never sends the request, the next reset raises a `BookError` naming it. A device surface refuses the step.

`ostler book missing` lists a request the screen's source answers on that no condition reads, under [the decision sections](running.md#decisions-the-book-does-not-model). `run --cells --parity` plays a flag's cells with the flag off and on, and its [report](running.md#playing-the-cells-of-a-change) names each difference a phase declares under `## Flag differences the book declares`.

## Typed inputs

A field, text area or date field a person fills declares the shape of the fixture field it takes,
and the check names one that does not. A select states its options, what its list holds, or a
shape. The shape is the HTTP `Field`, so `ignores=` and `why=` work as on an endpoint.

```python
from ostler.book import Field as Wire, Int, Str

title = Field("todo-title", TITLE, takes="title", holds=Wire(Str(max_len=120)))
quantity = Field("todo-quantity", QUANTITY, takes="quantity", holds=Wire(Int(), required=False))
due = DateField("todo-due", DUE, takes="due_on", holds=Wire(Str(format="date"), required=False))
```

A required text is also tried blank, and a number is also tried with text.
`takes` and `holds` come together. The interaction on that screen then gets input classes,
and twins for each typed input. A date also gets a pair either side of the clock's midnight,
`today` and the day after. When the model reads a pair alike and the page answers it apart
(the rows it shows, or its refusal), the run reports it `underspecified`. A browser that
rejects a typed value, such as text in a date input, makes the class unreachable and not a
failure. The surface must leave the screen as it found it when `fill` raises `CannotReach`.
A select is weighed on what it offers, so it gets no twins of spelling, such as case or spaces.
[inputs.md](inputs.md) lists the classes and twins each shape gets.

A stated shape is tried only through an interaction of that screen whose fixture has the field,
and the check names a stated field that no interaction fills. The run's `fields:` line says how
many stated fields it tried.

## A mobile app is a screen book on a device

A mobile book uses the same screens, components, interactions, typed inputs and recording as a web
book. Its surface subclasses `MobileSurface`, sets `app_id`, and `self.browser` is a `Device` on an
Android emulator or phone (`ANDROID_SERIAL` picks it). A component's `id` is the app's semantics
identifier (a Flutter `TestId`); one without an id is found by its visible text or hint.

| `Device` verb | does |
| --- | --- |
| `clear()`, `launch()`, `forward(port)` | wipe the app's data, start it, forward a device port |
| `press`, `fill`, `value`, `text`, `disabled`, `visible`, `wait_for` | as on the web |
| `heard(prefixes)`, `await_heard(prefixes, present)` | a snackbar or label by its first words |
| `await_value(component, text)` | a field comes to hold a value |

`fill` on a `select` opens the list with a tap and reads the entries that appeared: the texts on the
screen after the tap that were not on it before, top to bottom then left to right. The choice before
the tap is the select's own text. A phone judges `derived` (from `request(...)` through a `listens` proxy, or from `asked`), `always`, `never`,
`entries` and `picked` as the web does, then taps the entry whose text is the value. A value the list
does not show closes it with Android back and is a `CannotReach` that names what it offers. A phone
with no `listens` sees no request, so a list whose `given` is `request(...)` or `handed(...)` is a fault
saying so, and `handed(...)` is that fault on a phone with `listens` too.

`listens = {19080: "api"}` on the `MobileSurface` maps a host port the app sends its requests to onto
the environment host those requests are for. While the surface runs, ostler holds a recording reverse
proxy on that port, forwarding to the copy's address of the host, so a plain HTTP target needs no
certificate and the app needs no change. After a step starts, a list stated `request("GET", "/v1/items")`
is judged from the first matching exchange the app sent through the proxy since the step began, else
the last one before it, its body and URL. A port already held fails the start and names the holder. An app that reaches the
backend through a bridge on that port (a `socat` step) leaves the port to ostler: drop the bridge.
`labels(component)` opens a list, judges it as a pick does, and closes it. `picked` is judged again after `launch()`
or `clear()`.

A device has one size, so an interaction that states a `viewport` is a `BookError` on a phone. A
phase's `shows`, `hides` and `disabled` are judged as on the web. A device reads no component
states, so a phase that claims `states` fails its step on a phone with a fault that says so.

A desktop play runs on Linux, Windows and macOS, each through the screen reader service of its
system: AT-SPI on Linux, UI Automation on Windows, the accessibility service on macOS. Each system
needs its own setup before a play:

| System | What the machine needs |
|---|---|
| Linux | `xvfb`, `dbus`, `at-spi2-core`, `gnome-keyring`, `libglib2.0-bin`, `python3-gi` and `gir1.2-atspi-2.0`. The play opens a display nobody sees, so the desktop in use stays free. |
| Windows | A person signed in with the screen unlocked, because the play drives that desktop. An SSH session runs in session 0 and has no desktop, so it is refused. |
| macOS | A person signed in with the screen unlocked, and the terminal granted Accessibility and Screen Recording in Privacy and Security. |

Every system needs `ffmpeg` on the `PATH` to film. On Windows and macOS the play drives the real
desktop, so a person must not type or move windows during it. A key stated `ctrl` is Cmd on a Mac.
`make test-desktop` in stablemate plays a small window and says whether the machine is ready.

A desktop window reads a phase's `states` from the screen reader states of the node: expanded,
checked, selected, pressed, invalid and busy, each through the attribute the web reads. A claim on
any other aspect fails its step naming the aspect the service cannot carry. A state the app tells
the service nothing of fails its step and names the gap, and never reads as false. On Linux a
desktop text input reports itself editable whether or not it takes keys, so a phase that lists a
`Field` in `disabled` fails its step with a fault that names the gap. A toolkit may drop a state on
its way to AT-SPI: AccessKit 0.19 forwards a toggle as pressed and drops expanded, so a gpui book
claims an open toggle pressed.

A desktop step that states a `viewport` plays with the window at that size. The step waits until the
app laid itself out at it, and the next step without one plays at the size the app opened at. The
session's display is 1280x800 on Linux and the screen's own size elsewhere, so a larger viewport is
a `BookError`.

`Text("saved", does="...", announced=POLITE)` states that a screen reader hears the text, `POLITE`
or `ASSERTIVE`. Every interaction on a desktop is judged against it: a text that appeared or changed
is heard once at that urgency, and a text that stood and stayed the same is silent, through a resize
too. What the window opens with is not judged. Give a step that clears a text and a step that shows
the same text again an interaction each, because one step that does both reads as a repeat. The web
and a phone do not judge `announced`.

A desktop play films the display with ffmpeg, one video per journey under the run's
`videos/` folder. A failing step also keeps one frame of the display as it was when the step
failed, and the run names it beside the video.

`fill` types with `adb input text`, so text outside printable ASCII is a `CannotReach`. It reads
the field back and types again, up to three times, when a keystroke was lost. The video comes from
`adb screenrecord`. The app's backstage (an auth account, a bridge that signs the device in) lives
in the book's `backstage.py`, and a surface stays short.

