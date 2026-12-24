# The words of a Format v1 book

Every symbol a Format v1 book imports from `ostler.servicebook`, its parameters, and what `ostler book check` refuses.

## Contents

- [The front of a book](#the-front-of-a-book)
- [Files a program writes](#files-a-program-writes)
- [Fields, lists, and records](#fields-lists-and-records)
- [State](#state)
- [Business](#business)
- [Surface](#surface)
- [Declarations](#declarations)
- [Outcomes](#outcomes)
- [Proving and supplied values](#proving-and-supplied-values)
- [Retired format=0 constructs](#retired-format0-constructs)
- [What check refuses](#what-check-refuses)

## The front of a book

`Service(name, *, about, format=1, app=None, documentation=(), entries=(), ignore=())` sits in `service.py` as `service = Service(...)`.

- `name`: valid Python identifier matching the book's folder name.
- `format`: `1` (must match `format = 1` in `services/<repo>/shared/__init__.py`).
- `about`: one sentence describing what the service does.
- `app` or `documentation`: code subfolder in the repository, or documentation URLs for a vendor book under `services/third_party/<vendor>/`. Give exactly one.
- `entries`: tuple of `Entry(name, kind, *, address, proof=None)`. `kind` is `"http"`, `"grpc"`, `"page"`, `"mobile"`, `"desktop"`, `"command"`, `"event"`, `"clock"`, or `"files"`. A `"files"` entry's `address` names a folder of the stack, and its Endpoints read and write the files there: see [Files a program writes](#files-a-program-writes). A `"desktop"` entry's `address` names a stack service marked `desktop: true`, and its Screens and Interactions play in the app's window. A `"mobile"` entry's `address` names one marked `mobile: true`, and they play in the app on an Android phone. An http or grpc entry sends the actor's proof as `Bearer`. `proof=Basic("email", "token")` makes it HTTP Basic from the two `told` values with those names. Export each `Entry` as a module variable so `infra` `Resource.runs` can import it directly.
- `ignore`: glob patterns for non-product files left out on purpose (tests, generated code, configs).

## Files a program writes

A `"files"` entry holds the files a program keeps in a folder as a service holds its resources. State them with ordinary Endpoints under `surface/<entry>/`.

- `GET /{epic}/epic.md` answers `200` with the names and values of the front matter, all as text, and what follows it as `text`. A file with no front matter gives `text` alone. A `.json` file gives its own value. A missing file answers `404`, and one that does not read answers `415`.
- `GET /{path}` of a file that is no text answers `200` with `digest` and `size` in bytes. Two files with one `digest` are the same byte for byte. A picture answers `width`, `height` and `colours` too: its 20 most used colours, each a `colour` such as `#3ca03c` with the `pixels` it fills. A picture that does not open answers `415`. Reading one needs ostler's `vet` extra.
- `GET /` and any path that ends in `/` answer `200` with `entries`, one `path` for every file beneath, in the order of their names. A link and a pipe are listed as files, and a link is not followed. A folder that shows nothing inside it is listed with a `/` at its end. A folder that does not exist answers `404`.
- `PUT` writes the fields sent, with `text` after the front matter. It answers `201` for a new file and `204` for one it replaced. `DELETE` answers `204`.
- A path that leaves the folder, and a file the system refuses, answer `403`.

A journey uses `PUT` for the files that stood there before the app, and `GET` for what the app wrote. The app may write after the press that asked for it, so read a file it is still writing with `until`.

## Fields, lists, and records

- `Field(kind=str, *, required=True, null=False, least=None, most=None, one_of=(), example=None, code=())`: one value and its enforced limits. `null=True` states an answer that may give null there. The key still has to be there, unless `required=False` says it may be left out. Constrained strings (email, slug, URL) inside `Validate(...)` require `example=`.
- `Opaque(kind=str, *, why="")`: a value the service generates (id, timestamp, signature).
- `Listed(of, state=None, *, required=True, null=False, least=None, most=None, order=None, newest_first=False, page=None)`: list payload in an answer or request `body`. `null=True` states an answer that may give null in place of the list, and a journey reads it as an empty list. Also supports generic typing `Listed[Record, State, Most]` (e.g., `Listed[Event, StoredEvents, Literal[20]]`) for editor `F12` navigation. Name the `state` when the list shows every record kept there: a play then refuses a list that lost a record it made, apart from one a sent filter leaves out, one older than a full list, and one another person made. Leave `state` out when the service picks the records by a rule the request does not carry. `newest_first=True` with no `order` reads the one time field of the record. A `bool` field of the answer named like a field of the listed record says whether the records carry it.
- `Record`: class whose attributes are `Field`/`Opaque` declarations, with optional `unique = ("field",)`, the field that tells two of them apart when there is no `id`, and `state = States(...)`. Non-mutating readers are inferred statically from `Answer`s; every `Record` needs a non-mutating reader or `Unseen(Record, ...)`.

## State

`class StoredEvents(State[Event, EventsTable]):` declares one service-wide persistent or browser-local state.

- Type arguments `State[Record, Resource]` auto-populate `each` and `where`.
- Inner `class Value(StrEnum):` auto-populates `permitted` in declaration order (normal value first).
- `where`: infrastructure `Resource` (or tuple), `InMemory(program)`, `InBrowser(place)`, or a vendor `Operation`.
- `copy_of`: upstream `Operation`, `Screen`, or `Flag` when this state is a cache or mirror.
- `starts`: initial permitted value.

Only an `Action` reads a `State` (via `From`) or writes it (via `Writes`). Every non-`copy_of`, non-vendor `State` must have a writer (`Writes`), a `Fixture`, or an `Unseen` entry for every permitted value. One `Record` and one storage `Resource` belong to one non-`copy_of` owner across sibling books.

## Business

`Action` declares inputs as typed class attributes (`From`, `Condition`, `OneOf`, `Field`, `Validate`) and implements `def result(self) -> ...:` reading them via `self.<name>`.

- `Action` never calls an `Operation` or `Screen` of its own book.
- Every `Action` must be reached by at least one `Operation`, `Screen`, `Interaction`, or `Frame` (no orphan actions).
- Every declared attribute must be read in at least one branch of `result(self)`.

## Surface

Every surface element is invoked in journeys/fixtures with `.by(actor, expect=AnswerClass, **sends)`. When a `Condition` decides the answer and the request does not show which value holds, name the value the earlier steps brought about: `ListOrders.by(supplier, expect=ListOrders.case(allowance="full"))`. It works for a `Screen` and an `Interaction` too, reaches the conditions of the actions below, and holds for that one step. `Screen.by(None)` opens a page behind a sign-in with nobody signed in, and `answer.seen` is the sign-in screen it leads to. A person the page sends elsewhere is played by naming that case: `Dashboard.by(newcomer, expect=Dashboard.case(account="incomplete"))` ends on the screen of the case's `GoesTo`, and the answer and the next step are about that screen. The person signs in first, in a step of their own. With no `expect`, the screen itself must show. Declare allowed callers with `by = actor` (or `class Op(Endpoint, by=(a, b)):` in the class header).

**Operations** (`Endpoint`, `Rpc`, `Command`, `Heard`, `Tick`) share `entry`, `by`, `takes`, `calls`, `needs`, and `def result(self)`.

- `entry`: `Entry` served; required when the service declares multiple entries of that `kind`.
- `takes`: main request fields bound to action declarations or `Record.id`.
- `calls`: non-branching, single-outcome `Call(Op)` side calls only. Any multi-outcome downstream call uses `From(Op, *lost, sends={...}, collapse={...})`.
- `needs`: tuple of `(Resource, *rights)` (or `Grant`) required whenever the operation's chain reaches a `Resource` with `allows`; verified statically against `Resource.allows`.
- `Endpoint`: `route = "METHOD /path/{param}"`, optional `headers = {"Authorization": CheckCaller.token}`, optional `body = Listed(...)` or `Field(bytes)`.
- `Rpc`: `method = "package.Service/Method"`, optional `metadata` (lower-case keys), optional `streaming` (`"server"`, `"client"`, `"both"`).
- `Command`: `typed = "tool subcommand"`, optional `principal = ProgramResource` for local grant checks, `Option(...)` and `Setting(...)` declarations.
- `Heard`: `message`, `comes_from`, `within`, optional `failed` dead-letter `Resource`.
- `Tick`: `every`, optional `within`.

**UI surfaces** (`Frame`, `Screen`, `Interaction`):

- `reads = (Call(Op), SomeAction)` on a `Frame`, `Screen` or `Interaction`: the calls it makes whose answers change nothing it shows. `Call(Op)` is for a call with one outcome. A call with several is `From(Op, ..., collapse={...})`, and an `Action` holds several such calls that one place makes. A call the page may skip, such as one whose answer the browser keeps, is a case of that `Action`: `held = OneOf("asked", "kept", ...)`, with a result that needs the answer only when asked. A call whose failure the page shows is no `reads`: take the action with `From` and tell the outcomes apart in `result(self)`.
- `Frame`: shared shell with `Part`s, optional `reads`, and `def result(self) -> Shows:` checking `self.actor` before rendering `{actor.email}`. Evaluated once in `cases`. A play holds every page to one case of its frame. In a part of a frame or of a screen it fills `{actor.email}` from whoever signed in through that browser.
- `Screen`: `path`, `by`, `frame` (`Frame` class or `None`; required when multiple `Frame`s exist), `Part`s, `reads`, and `def result(self) -> Shows | GoesTo:`. Screens with `by=` must read `self.actor` in `result(self)`. Page-load actions may write only `InBrowser` states.
- `Shows(self.table, rows=self.events)`: the table's rows show that list, in the list's order. A page that orders or trims the list itself says so in plain text, as in `rows="the same events, oldest first"`, and the play then leaves the rows to the scenarios.
- On a phone, Android names a control's class and no role of a text. A text takes the role of the book's `Part` that carries its name, and a repeated card is one `Part` with a blank for what differs, as in `Part("button", "{title}, {status}")`. A phone tells two states: disabled, and whether a box, a switch or a choice is ticked. A play scrolls a screen longer than the phone, so state every part a person reaches by scrolling.
- `Part(role, name=None, *, lists=None, when=None, unless=None, inside=None, code=())`: `inside` must be a typed parent `Part`, never a string, and a part inside a shown one is due with it unless the case names it in `hides`. A play looks for a part with `inside` within that parent, so two buttons of one name in two groups are two parts. On a phone, a text or a heading holds nothing, so a control `inside` one is a control under that label, down to the next label in line with it. `name` may leave a blank for what differs from one page to the next: `{project}` stands for any text and `{count:number}` for a number, as in `Part("status", "{count:number} issues in {project}")`.
- A part that repeats for each entry of a list names that list, as in `device = Part("article", "{model} {tag}", lists="devices")`, where `devices` is a field of the answer of a call the page makes. A play then wants one card for each entry the service gave, named by that entry, and none when the list is empty. List it in `Shows` like any other part, with no case of its own for an empty list. `heading = Part("heading", "On loan", when=device)` shows only when there is a device. `nobody = Part("paragraph", "Nothing on loan.", unless=device)` shows only when there is none. A part `inside` the card comes and goes with it. All three are for a `Screen` alone. A page that shows only some of the entries it got has no `lists`: a scenario holds what it leaves out.
- `window_title` on a `Screen`, or on one `Shows`, is the title of the browser tab or of the desktop window, as in `window_title = "Orders ({count})"`. The value on the `Shows` replaces the one on the screen.
- `Interaction`: `on` (`Screen` or `Frame`), `touches` (`Part`, `Press`, `Paste`, `Drag`, `Drop`, `Outside`, `Back`, `Pull`, or a tuple of them, in the order they happen), `takes`, optional `sends: ResultType = From(OpOrAction)`, and mandatory `def result(self) -> GoesTo | Shows:`. The play holds each call the page makes against that call's own book, then holds the window to the case those answers leave. A `GoesTo` must open the target's `path`, and the target's reads are held too, so a change the app dropped fails there. A call reaches its service at the service's address, or through a gateway's `forwards` in `stack.yml`.
- A control takes the value the step sends under its part's name, in the way its role takes one:
  - `textbox`, `searchbox`, `spinbutton`, `slider`: the value is typed or set. A step that touches one and sends nothing for it fails.
  - `combobox`, `listbox`, `radiogroup`: the value is the entry as a person reads it. A `listbox` or `radiogroup` with no value fails. A `combobox` with no value opens.
  - `checkbox`, `switch`: `True` or `False` is the state it ends in. With no value it is clicked.
  - A file field, which a browser shows as a `button` named by its label: `Upload("photo.png", holds)`, where `holds` is text, bytes, or what a JSON file holds. On a phone the part is the control that opens the photo picker. The play puts the image among the phone's photos and picks it there as the newest. `holds` is then the bytes of a real image.
  - Any other control is clicked.
- A blank in a touched part's name takes the sent value of the same name, so `Part("button", "Open {key}")` with `key="ACME-2"` presses that row's button.
- A control every row or card repeats under one name goes `inside` the repeated part, and the step sends what tells that one apart: `card = Part("article", "{model} {tag}")`, `report = Part("button", "Report a problem", inside=card)`, then `OpenReport.by(member, model="ThinkBook 14")`.
- `Press("Enter")`, `Press("ctrl+k")`: a key on whatever holds the focus, spelled as a browser spells it (`Enter`, `Escape`, `Tab`, `Space`, `ArrowDown`, `F2`, one character), after any of `ctrl`, `shift`, `alt`, `meta`. On a phone it is a key of the keyboard, so nothing is held down with it.
- `Holding("shift", Page.row)`: clicks a part with keys held down, which is how a person picks a range or one more. The keys are any of `ctrl`, `shift`, `alt`, `meta`, joined by a `+`.
- `Hover(Page.help)`: rests the pointer on a control or a plain text such as a label, for a hint the `Shows` then names as a `Part("tooltip", ...)`.
- `Drag(Board.card, onto=Board.column)`: takes hold of the middle of one part and lets go on the middle of the other. A place between two rows is said by the row it lands on. `Drag(Board.card, onto=Board.column, press="Escape")` presses the key over the second part before it lets go, which is how a person gives a drag up. Both parts must be in view on a desktop.
- `Drop(Dialog.zone)`: lets go of a file from the person's own folders over a part. The step sends the file under the part's name, as in `zone=Upload("plan.docx", holds)`.
- `Outside(Page.menu)`: a click beside a part, which is how a person closes what stands open. The play picks a place no control takes. A part that fills the window leaves no such place, and the step fails.
- `Back()`: the browser's back button, or the phone's. The screen it lands on is the `GoesTo` of the `result`.
- `Pull()`: pulls a phone's screen down past its top, which asks for its content again. The `sends` names the read it repeats.
- `Accept("Delete {name}?")`, `Dismiss("Delete {name}?")`: OK or Cancel in a box the browser draws itself. It stands after the act that opens the box. A box the book does not name is cancelled and fails the step, and so does a named box that never opens.
- A play follows a link that opens a new tab, reads that tab, and goes back when it closes.
- `Shows(..., opens="https://vendor.test/issues/{key}")` on an `Interaction`: the web address the action opens outside the app, such as a vendor's page. The play reads the address and never loads the page. On a desktop app only Linux is read, through `xdg-open`. For a phone, macOS or Windows, state an `Unseen` with `kind="device"`.
- A desktop window takes a part, a `Press`, a `Paste` of plain text, and the values above, except for a `slider` and an `Upload`. It takes `Drag`, `Holding` and `Outside` too. A press on a row past the edge of a list turns the wheel over that list until the app draws the row, so the book states no scroll. `Hover`, `Drop`, `Back`, `Accept` and `Dismiss` need a browser page. A phone takes a part, an `Upload` of an image, a `Press` with nothing held, `Back`, `Outside` and `Pull`. Only a phone takes `Pull`.
- A play reports a control the screen shows and the book leaves out, whatever its kind. That holds for a declared `Part` too: a step whose `Shows` does not list a part of its screen fails when the part shows there. So leaving a part out states that it is absent, and `hides` is needed only for a part inside one that shows. A `radio` is not reported where the screen states its `radiogroup`.
- `Paste(Screen.part)`: pastes the value the step sends under the part's name into that part, beside what the field already holds. `Paste(part, html=True)` pastes it as a web page or a word processor copies it, in a browser only.
- `Shows(..., copied="https://acme.test/{key}")`: what an action left on the clipboard. The play empties the clipboard before the action, so an old value never passes. A blank takes the value the step sends or the answer holds under that name, and stands for any text otherwise. A browser gives a page a clipboard on https or on localhost only. A desktop play on Linux needs `xclip` for both words.

## Declarations

Every declaration sits on the class with its static type (`name: Type = Decl(...)`) and takes `code="path::symbol"` (or tuple of pointers) in non-vendor books.

| Word | Purpose | Notes |
| --- | --- | --- |
| `From(element, *lost, sends={}, collapse={}, code=())` | Reads a `State`, `Action`, cross-book `Operation`, or `Resource` | Cross-book multi-outcome `Operation` requires explicit `sends` for required `Field`s and exhaustive `collapse` covering every reachable `Answer` subclass plus `Unreachable` |
| `Condition(bindings, *, code=())` | Per-request, per-actor, or relational precondition | Every value maps to an `Actor`, `Fixture`, `State`, `Record`, `Record.state`, `Field`, `Group`, `Carries`, or value-scoped `Unseen` |
| `Carries(**sends)` | A value of a `Condition` made by what the request sends: `{"all text": Row, "a value that is no text": Carries(price=[42])}` | Literal values, under the names the operation `takes`. `run` sends them alone, and a journey step that sends the same values meets that case. A record's field, `Carries(order=Order.id)`, sends the value of the record the case's own fixture made, at any depth of the body |
| `OneOf(*names, of=None, alone="", code=())` | Caller-sent wire input or payload variant (first value normal) | Never use `of=Operation`; use `From(Operation, collapse=...)` |
| `Field(kind, ...)` | Single typed field bound directly on an `Action` | Emits boundary values (`given`, `missing`, `below least`, `past most`, `not a number`) |
| `Validate(fields, *, refused, by_field={}, by_kind={}, defaults={}, code=())` | Independent single-field bounds evaluated one-at-a-time | Avoids Cartesian explosion; constrained strings need `example=`, `Record.id` needs a `Fixture`. It breaks one field at a time by its limits. Spaces alone, or several bad fields in one request, are a `Condition` value: `Condition({"written": Claim, "only spaces": Carries(policy="   "), "two bad fields": Carries(policy="", amount=-1)})` |
| `Option(flag, group=None, *, default=None, code=())` | CLI option | Values of `group`, plus `missing`, `empty` |
| `Setting(name, group=None, *, default=None, of=None, code=())` | Environment variable | `of=` links to a `Service`, `Operation`, or `Resource`. A token names its `Actor`: `OneOf("a token", of=clerk)`, and the play signs that person in |

## Outcomes

- **Typed `Gives` subclasses** (`@dataclass_transform(frozen_default=True)`): `class EventsListed(Gives): events: Listed[Event, StoredEvents, Literal[20]]`. Plain `Gives("name", **fields)` stays supported for untyped cases.
- **Typed `Answer` subclasses** (`@dataclass_transform(frozen_default=True)`): `class EventsResponse(Answer, code=200): ...` or `class NotFound(Answer, code=404, shape="not found"): pass`. Avoid field names `code` or `fields` on `Answer` subclasses (use `shape={...}` when a JSON body carries keys literally named `"code"` or `"fields"`). A text body names what it tells in angle brackets, each one a field of the class: `class Token(Answer, code=200, shape="<token>")` with `token: str = Opaque(why="the service signs it")` states a sign-in whose whole answer is the proof. An object the service keys by an id is a mapping whose one key is the field: `pages: dict[str, Any] = {Page.pageId: {"order": Page.order, "titles": {Page.language: Field(str)}}}` holds every key to the field and every entry to the shape under it, however many there are. A journey reads one with `answer.pages[page.pageId]["order"]`.
- `return Refused(headers={"WWW-Authenticate": 'Bearer realm="<realm>"'})`: a header a caller relies on, such as `Location`, `Cache-Control`, `Access-Control-Allow-Origin` or `Retry-After`. A blank is in angle brackets, as in a text body. `None` for a header says the answer carries none by that name. The play reads the header of the answer, whatever the case of its name, and `metadata=` does the same for a gRPC answer.
- `Shows(*parts, hides=(), focus=None, checked=None, disabled=None, expanded=None, selected=None, pressed=None, invalid=None, busy=None, saves=None, copied=None, opens=None, window_title=None, layout=(), heard=(), **fields)` and `GoesTo(TargetScreen, **params)`: UI outcomes. An app that carries the screen on to an address below its own `path` still shows that screen, unless another screen of the book opens there. `focus` names the part that holds the focus. The other states take a part or a tuple, and `()` says no part shown is in that state. Every other shown part is held to not having it, and a keyword left out says nothing. `saves` is the name of the file the act downloads, with blanks as in a part's name. `saves=File(name, holds=(text, ...))` also says which words stand in the file, each with the same blanks. Line breaks do not count. A play reads text files, Excel workbooks (a tab stands between two cells), and PDF files when `pdftotext` is installed. A journey reads the text of each file the act saved in `page.seen.saved`, so two files can be held to each other. `heard` names the statuses and alerts already on the screen that this act raises again, such as a refusal that comes back after a retry. A screen reader must then hear each once more. Without it, a text that stands and is heard again is a fault. Only a desktop play takes `heard`.
- `layout=[LeftOf(menu, notes), Above(title, table), Over(dialog, notes)]` on a `Shows`: where one shown part sits against another. `LeftOf` and `Above` hold parts that stand side by side or stacked without covering each other. `Over` holds a part that covers some of the other. When that other part is another screen's, the page lies over that screen, as a banner over Home does: `Shows(self.banner, Home.title, layout=[Over(self.banner, Home.title)])`. The rest of the screen under it may show around it and is not a finding, and a phone reads the page as it stands, without scrolling. State it with a `viewport` when the page changes with its width. `Legible(part, ..., contrast=4.5)` in `layout` holds each part's text to that WCAG contrast ratio with its background, read from a picture of the page, the desktop window or the phone. `OnDark(part, ...)` and `OnLight(part, ...)` hold each part to a dark or a light ground, read the same way. Use them for what a theme switch changes.
- `viewport = Viewport(name, width, height)` on a `Screen` or an `Interaction`: the size the step plays at. Left out, the step plays at the browser's own size or the size the app opened its window at. A page in a browser that needs sideways scrolling at a stated size fails the play.
- `Writes(State, State.Value.X)`, `Sends(operation, **fields)`, `Logs(text)`: side effects. Non-refusal outcomes of mutating operations (`POST`/`PUT`/`PATCH`/`DELETE`, `Heard`, `Tick`) must emit `Writes`, `Sends`, an external mutation, or `Nothing(why)`.
- `Nothing(why)` and `Impossible(why)`.

## Proving and supplied values

- `@fixture(Record)` generator yielding `.by(...)` calls and returning a `Record`.
- `Journey` and `Promise(kind=...)` (`always`, `repeated`, `lasting`, `arriving`, `timed`) with `steps(self)`.
- `Journey.manual = "systems/<system>/manuals/<page>.md#U1"` makes a journey the scenario of that use case. `step(text, *, missing="", due="")` quotes a manual step. `missing` says what the app lacks to do it, and a play reports a bug. `due="products/<product>/milestones/<slug>"` names the milestone that will deliver it. A play proves the steps before it, lists the scenario under `due later` and reports no bug. `check` refuses a milestone that is absent, delivered or superseded.
- `turned(flag, actor, *, on=True)` turns a flag for one person until the journey ends.
- `answer.seen`: what the page shows. `.rows`, `.text`, `.has(role, name)`, `.value(role, name)`, `.names(role)`. `.names("option")` gives the name of every row in the order of the page, so a journey can hold their count, their order and that none repeats. On the desktop `.shared_ids` lists each accessibility id that two controls of the window carry, and each control that carries none as `no id: button "Close"`, so `assert page.seen.shared_ids == []` holds that every control has its own. `.hint(role, name)` reads what a desktop control says beside its name, such as `Close (Esc)`. On Linux it also reads the text an empty box shows, such as `Type a command`. A browser page tells neither, and asking there is refused. There, `Hover` shows the `tooltip`.
- `answer.passed`: the sign-in screens the person went through before the page showed, in order. Empty means they were still signed in. A person keeps one browser for the whole run, so a first visit opens with `yield clear("<page entry>")`.
- `until(request, shows, *, within)` asks again until `shows` holds. `until(Screen.by(actor), ...)` waits on the window that actor has open, so it states a screen that comes by itself: state the wait as the `Shows` of the interaction, then `until` the screen it leads to. It opens the screen only when the actor has no window.
- `restart(entry)`, `clear(entry)`, `later(...)`, `seed(...)`. `restart` on a desktop entry relaunches the app and keeps what it saved. `clear` on a desktop entry forgets the app's folders and keyring, and on a page entry closes every browser. On a mobile entry, `restart` opens the app again with its data kept, and `clear` erases the app's data.
- `stop(entry)` makes the server behind an http, gRPC, page or event entry stop answering, and `start(entry)` brings it back with what it saved. An open page stays open, so `until(Screen.by(actor), ...)` after a `stop` reads what it shows when its own calls fail. The `From` of the action behind the page must name `Unreachable`. What a journey leaves stopped starts again when it ends. A name is an entry of the journey's own book. To stop a server another book describes, import the `Entry` that book declares and give it: `stop(api_entry)`.
- `offline(entry)` takes the network from every open browser and from each one opened later, or from the phone, and `online(entry)` gives it back. Both name a page or a mobile entry. A call the page or the app makes meanwhile gets no answer, so its `From` must name `Unreachable`, as after a `stop`. The end of the journey gives the network back.
- `hold(Op)` keeps every request a page makes for that call waiting, and `yield release(Op)` lets them through and gives the last answer. A page that made the call owes no answer while it waits. Between the two a journey reads what the page shows only while it waits, such as a button that says `Saving…`. State that look as its own `Interaction`, with the call in its `reads`, and yield it after the `hold`. After the `release`, wait for the screen that follows with `until`. Both name an HTTP endpoint, and only a web page can be held. The end of the journey lets go of what is still held.
- `asked(Op, times=1, carried=None, query=None, **path)` holds how many calls the stack saw for that HTTP endpoint, from anyone, since the journey's last `asked` of it or since the journey began, and path parameters narrow the count to that path. A call the service received and never answered counts too. More than zero calls are waited for as long as a screen is, `times=0` is judged at once, and a step of a scenario that holds it shows something. `carried={...}` also holds what each of those calls sent: its JSON body must equal the value whole, so a field sent and not stated fails. It needs at least one call, and the stack keeps a body of up to 64 KiB. `query={"fields": "summary,status"}` holds what each of those calls sent after the `?` of its address: every name given has that one value, and other names are free.
- `kept(State, actor, least=1)` gives the records the browser of that person keeps for the state, as a list of its Record. It waits until the browser keeps at least that many, and `least=0` reads once, for a journey that says nothing is kept. The state names the store: `where = InBrowser("the page's database", database="acme-drafts", store="drafts")` for a store of IndexedDB, or `key="acme-draft"` for one JSON value of the local storage. It also names its Record, with every key the page writes: a key the Record does not hold is a finding. A field that holds another record is `Field(ThatRecord)`, and it is judged the same way. The person must have a page open.
- `lock(entry)` makes every try of a desktop app to read, save or remove a secret fail at once, and `unlock(entry)` or the end of the journey gives the store back with what it held. Both name a desktop entry whose stack service has `keyring: true`, and only a Linux play can lock.
- `away(entry)` leaves the app open and shows the phone's home screen, and `returned(entry)` comes back to the app as it was left. Both name a mobile entry. Between the two, other people act through other entries.
- `typed("evctl sned --order 1001", operator)` types a line as a person would, wrong words included, and gives `.code`, `.text` and the printed lines. Use it for a line no `Command` states. A `Command` stays the way to ask for a right one.
- `signed_in_again(reader)` gives the same person a new proof, after something ended the old one.
- `starts_empty = True` on a `Journey` plays it on a stack with no data. It starts the stack again, so use it only for what a person sees before anything happened.
- `Unseen(of=None, why="", *, kind=..., proven_in=None)`: `kind` must be one of `"runtime"`, `"device"`, `"clock"`, `"cost"`, `"external"`. Target `Element.case(...)`, `State.<value>`, `Record.field`, or a value inside `Condition`.
- `secret(name=None)`, `wrong_secret()`, `address(entry, path="")`, `unique("prefix-{}")`. A step of a request or of a screen takes each of them as a value sent. `unique(...)` is a text of its own, so a journey can keep it, put it inside a payload and compare it with what the app shows. As the default of a fixture it is new for each call. `address` of a `"files"` entry gives a path on disk, which is what a step types where the app asks for a folder.

## Retired format=0 constructs

`check` refuses all of these on `format=1` books: `Dependency`, `Rule`, `Record.read_by`, `Action.takes`, `Action.change`, `Operation.does`, `Operation.answers`, `Screen.others_see`, `Interaction.leads_to`, `Text`, `Whole`, `Newest`, `Matches`, string `Part.inside`, string `Call(dep, "Name")`, `Call.refused`, `OneOf(..., of=Operation)`, and string `Resource.runs`.

## What check refuses

- Non-identifier repo, service, folder, or file names; `Service.format` mismatching `shared/__init__.py`; reserved-folder misuse (`model/` with surfaces, `shared/` with `State`/`Record`); multi-file `source=`.
- Any retired format=0 construct.
- Missing docstring, missing `source`, missing `code=`, broken cross-book link, or unknown `decisions/*.md` element name.
- Orphan `Action`, unread declared attribute in `result(self)`, a server `Action` calling an `Endpoint` of its own book (an `Action` only a page reaches may), surface reading a `State` directly, or non-UI operation reaching an `InBrowser` state.
- Mutating non-refusal outcome with zero side effects and no `Nothing(why)`.
- `Screen` mutating persistent state on load, missing `self.actor` when `by=` is set, missing `frame=` when multiple `Frame`s exist, or rendering `{actor.email}` on an anonymous branch.
- Disconnected `Interaction` without `result(self)`, or one that touches a part a person only reads, such as a `status`. A `heading` is touched where pressing it opens it for editing.
- `State` with zero writers/fixtures/`Unseen`, duplicate `Record` or storage `Resource` owners across sibling books, or `Record` with no non-mutating reader.
- Multi-outcome `Call(Op)`, incomplete `From(Op, sends=, collapse=)`, missing or ungranted `Operation.needs` against `Resource.allows`.
- Invalid `Unseen.kind`, missing `proven_in` pointer (with `--app`), or whole-operation `Unseen` hiding playable cases.
- Hardcoded secrets or email literals in `Actor(...)` or dicts; single-step error journeys or raw `.code`/`.text` assertions in `Journey.steps`.
