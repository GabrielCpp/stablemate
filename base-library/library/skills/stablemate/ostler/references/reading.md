# Reading

A book is read one way only, and this page gives the rules of that reading.

A builder who holds a book and never saw the app meets these rules first. A writer uses the same rules to know what a line promises. Two builders who follow them make two apps that nobody can tell apart. The page opens with one whole small book, says how it runs, then gives each rule and the form of each way in. The [words](words.md) page holds the meaning of every word used here.

## One whole book

A shop keeps a guest book. A guest types `guest sign Ana`, and the owner types `guest list`. This is the whole book of that command, with nothing left out. Each block is one file, under its path, because a book holds one item per file. [Folder](folder.md) says where each item goes. On the other pages the blocks leave the import lines out.

`service.py`

```python
from ostler.words import *
from .entries.sign import Sign
from .entries.read import Read
from .entries.anything_else import AnythingElse

class SmallService(Service):
    """Keeps the guest book of a shop."""
    entries = (Sign, Read, AnythingElse)
    without = {"start": "it prints nothing and needs nothing to start",
               "stop": "each command starts and ends alone",
               "settings": "it is the same everywhere it runs",
               "logs": "it prints no line while it runs"}
```

`entries/sign.py`

```python
from ostler.words import *
from ..values.guest import Guest
from ..core.sign_book import NotKept, SignBook, Welcomed

@rule((("  Ana ",), "Ana"), (("  ",), ""))
def trimmed(typed):
    """The text with the spaces around it gone."""
    return typed.strip()

class BadName(Result): pass

class Sign(Entry):
    on = command; address = "guest sign NAME"
    takes = {"name": From("argument", name="NAME", of=Guest.name, check=trimmed, wrong=BadName)}
    runs = SignBook
    answers = {Welcomed: Shows(command, out=Exact("Welcome, {name}."), exit=0),
               BadName: Shows(command, err=Exact("A name has 1 to 40 letters."), exit=2),
               NotKept: Shows(command, err=Exact("The book cannot be written."), exit=1)}
```

`entries/read.py`

```python
from ostler.words import *
from ..values.guest import Guest
from ..core.list_guests import AllGuests, CannotRead, ListGuests, NoneYet

class Read(Entry):
    on = command; address = "guest list"
    runs = ListGuests
    answers = {AllGuests: Shows(command, out=Each(Listed(Guest, by="as given"), Exact("{name}")), exit=0),
               NoneYet: Shows(command, out=Exact("Nobody yet."), exit=0),
               CannotRead: Shows(command, err=Exact("The book cannot be read."), exit=1)}
```

`entries/anything_else.py`

```python
from ostler.words import *

class AnythingElse(Entry):
    on = command; address = "anything else"
    gives = Shows(command, err=Exact("usage: guest sign NAME | guest list"), exit=2)
```

`core/list_guests.py`

```python
from ostler.words import *
from ..values.guest import Guest
from ..places.read_lines import ReadLines

class AllGuests(Result): guests = [Guest]

class NoneYet(Result): pass

class CannotRead(Result): pass

class ListGuests(Core):
    results = (AllGuests, NoneYet, CannotRead)
    def run(self):
        read = yield ReadLines()
        if read.refused:
            return CannotRead()
        return NoneYet() if read.answer == "nothing" else AllGuests(guests=read.rows)
```

`core/sign_book.py`

```python
from ostler.words import *
from ..values.guest import Guest
from ..places.add_line import AddLine

class Welcomed(Result): name = Guest.name

class NotKept(Result): pass

class SignBook(Core):
    results = (Welcomed, NotKept)
    def run(self, name: Guest.name):
        added = yield AddLine(name=name)
        return NotKept() if added.refused else Welcomed(name=name)
```

`places/add_line.py`

```python
from ostler.words import *
from .guest_file import GuestFile

class AddLine(Move):
    to = GuestFile; does = "append"; within = "2 seconds"
    changes = GuestFile.name
    answers = {"written": seen("2026-12-24", "captures/guests.txt"), None: "refused"}
```

`places/guest_file.py`

```python
from ostler.words import *
from ..values.guest import Guest

class GuestFile(Place):
    at = At(file, "guests.txt", line_end="lf")
    absent = "made"; damaged = "left"; read_by = "the person, in any editor"
    sample = "captures/guests.txt"
    name = Keeps(Guest.name, "one line each")
```

`places/read_lines.py`

```python
from ostler.words import *
from .guest_file import GuestFile

class ReadLines(Move):
    to = GuestFile; does = "read"; within = "2 seconds"
    gives = {"name": GuestFile.name}
    answers = {"content": seen("2026-12-24", "captures/guests.txt"),
               "nothing": seen("2026-12-24", "captures/none.txt"), None: "refused"}
```

`values/guest.py`

```python
from ostler.words import *

class Guest(Record):
    """One person who signed the guest book."""
    name = Field(str, least=1, longest=40)
```

Here is what happens when somebody types `guest sign "  Ana "`:

1. The words typed match the address `guest sign NAME`, so the entry `Sign` starts.
2. `takes` reads the input `name`. Its `check` rule gives `Ana`, without the spaces.
3. `runs` starts the core `SignBook` with that name.
4. The core yields `AddLine`. The app adds the line `Ana` to `guests.txt`, and makes the file when it is not there.
5. The place answers `written`. The core ends in `Welcomed(name="Ana")`.
6. `answers` says what `Welcomed` gives: the line `Welcome, Ana.` on standard output, and exit number 0.

With an empty name, step 2 ends in `BadName`. The core never starts and no file is touched. With a full disk, step 4 is refused, and the core ends in `NotKept`.

## The three layers

A book says each feature in three layers, and each word belongs to one of them.

| Layer | Question | Written with |
|---|---|---|
| What goes in | Who starts it, with what, and what do they get back? | `Entry`, `Screen`, `Around`, `Act`, `From`, `Shows` |
| What is decided | Which end does it come to, and after which steps? | `Core`, `Result`, `rule` |
| What comes out | What is written, read or asked outside the app? | `Place`, `Keeps`, `Move` |

`Record` and `Field` name the values that travel between the layers. A core never names a page or a status number. An entry never names a table.

## Rules for the whole book

1. **What the book does not say does not happen.** A request, a stored value, a printed line, a field of an answer or a part of a page that no line states is an error of the new app. A value may differ only when the book marks it: `free` names it with a reason, or `drawn` says the app makes it. A book with no line for a log means that the new app writes no log. That is an answer and not a gap. A play that sees the app do something no line states reports a gap, and lists each line of the code that no play ran as unseen.
2. **What the book says happens exactly.** `Exact("Ana")` is those three letters. `within = "5 seconds"` is five seconds.
3. **A sentence between triple quotes explains.** It decides nothing. When it disagrees with the code below it, the code holds and the writer has a defect to repair.
4. **A class name is a label.** The new app may name its code as it likes. What other people meet keeps its name: addresses, texts, and the names inside `Keeps`, `At`, `header`, `body` and `From`.
5. **A field is the same thing wherever it stands.** `Note.id` in an answer and `Note.id` in an address mean the same value, so the one can be handed to the other. [Chains](chains.md) shows what follows. Two names that only look alike, such as an `id` here and an `id` there, are not tied.
6. **An example is part of the book.** Each example of a rule, and each file named by `sample` or `seen`, holds for the new app.
7. **A question is never guessed.** `assumed(...)` is an answer the writer believes and nobody has seen. A builder follows it and says so. `asked(...)` is an open question. A builder reports it, as any other gap, and does not fill it. The rest of the line still holds.
8. **Every file the app decides by is in the book.** A prompt, a table of rules, a list the app starts with and a trained model are files kept beside the book, each named by a place or an `Engine`. What the app collects while it runs is not.
9. **Nothing is left to a library.** An app often gets an order, a number's form, a date's form or a box's habit from a library nobody set up. The book writes what comes out, as a rule or a value. The builder then needs no copy of that library.

## Rules for what goes in

1. **One entry answers.** The entry whose address fits is taken. An address with fixed words wins over one with a `{blank}` in the same spot. When none fits, the entry with the address `anything else` answers. A command line with the right words and a bad value still fits its own entry, so its `wrong` answers.
2. **The door comes before the inputs.** `open_to = "everyone"` lets each caller in. `open_to = SignedIn` first runs the one core that can end in `SignedIn`. When it ends otherwise, that end is the answer, and nothing more runs. The fields of `SignedIn` are then known to the entry's own core by their names. An `open_to` on the entry replaces the one of its `Around`. What the `Around` adds to every answer still reaches the entry. On a page the door runs before each `Loads` and each `Runs`. When it ends otherwise, that end is answered and the core does not start.
3. **Inputs are read in the order `takes` lists them.** For each one: a missing input gets its `starts`, which need not fit the limits. With no `starts`, it ends in `missing`, or in `wrong` when `missing` is not written. Next comes the type of the field. Next, the `check` rule turns what came into the value, and `None` makes it wrong. An address, a header or a command line gives that rule the text as it came. The limits of the field come last. A `Setting` may stand in `takes` by its own name, and needs no `wrong`. A value in a path is always there, so a value that does not fit simply names nothing.
4. **The first wrong input ends the entry.** Its `wrong` names the Result, and the core does not start. The answer may name that input, as in `No item {number}.`, and shows it as it came. An input that names a record is taken as its id, never as a plain text the core turns into one: `"number": From("argument", name="ID", of=Item.id, check=item_id, missing=Usage, wrong=NoItem)`. The play then sends ids the app holds. A page says the same for what a person typed, in `with_`: `with_={"nick": From("held", name="nick", of=Nick.name, wrong=NotNamed)}`. The first `nick` is the input of the core, and `name` is the held value of the page. Each input that a person typed or chose, and whose field has a limit, says its `wrong` this way. The page then shows that end as it shows any end of the core.
5. **Every end has one answer.** `answers` pairs each Result with a `Shows`. The Result of a `wrong` is answered here too, and does not stand in the core's `results`. An `Around` adds answers for all the entries it covers, and what an entry says itself wins. `adds` puts its facts on every answer of those entries, refusals too. `says_nothing_on` lists the ends nobody is told of.
6. **`gives` replaces a core.** An entry that decides nothing gives its one `Shows` each time.
7. **Inputs reach the core by name.** `run(self, name: Guest.name)` gets the input called `name`. It comes from `takes`, a blank of the address, the fields of the `open_to` Result, or `with_` on a page. A `Loads` or a `Runs` finds a blank of the page's address by itself, so `with_` need not name it. On the way out, `Created(note=added)` fills each field of the record from what the move wrote or gave, by name. A field nobody set has its `starts`.
8. **A `Setting` is read once, when the app starts.** Its sources are tried from left to right, and the first that has a value wins. Then comes `starts`. `missing` is what the app says before it stops. A core gets one as an input of its `run`, as in `run(self, secret: Notice.secret, expected: company_secret)`. A value that differs between a developer's copy, staging and production is a `Setting`. The book says what the value is for, and holds none of the values.

## Rules for what every entry shares

Each point below is answered once, in an `Around` or in the `Service`. The check refuses a book that passes over one. "Not there" is an answer.

1. **`under` stands before each address.** With `under = "/api"`, `address = "GET /notes"` answers at `/api/notes`, and each link to it says so too. `under = ""` says there is nothing.
2. **`body` says how a body is read.** `Body(missing=, unreadable=, after=, capitals=, longest=, too_large=)` names the Result of each. It is read after the door and before the inputs. `empty` for `missing` means that no body counts as `{}`, so each input then gets its own `starts` or `missing`.
3. **`again` is a name given twice**, in a query or as an option: the `first` value counts, the `last` one, or it ends in a Result.
4. **`other_method` is a known address asked with another method.** It is a whole answer that states each of its headers, for `adds` does not reach it. `{methods}` is the list of those the address has, and `{methods_and_head}` the same with `HEAD` beside `GET`. Write `(SignedIn, Shows(...))` when the door runs first. `"anything else"` sends it to the entry of that name.
5. **`origins` is a page of another site.** `Origins(...)` says who is let in, what is put on the answers, and the answer when a browser asks first with `OPTIONS`. `"not looked at"` says that each caller gets the same.
6. **`options` is how a command line is read.** `Options(unknown=, equals=)` says what an option nobody knows gives, and whether `--days=3` is `--days 3`.
7. **`adds` states the kind of each answer.** `header={"Content-Type": Exact("application/json")}` stands there once. An answer with no body has none.
8. **`without` in the `Service` names what the app does not have.** When its owner wants the log left out of the book, that is the reason under `logs`, and no play then compares it. An app has a start, a stop, settings and log lines. Write each as an item, or give the reason it is missing: `without = {"stop": "a call that runs is cut off like any other"}`.

[Sharing](sharing.md) has all of them in one `Around`.

## How each way in is written

An entry has the same form for every kind of app. Four parts change with its surface: `on`, `address`, where `takes` finds its inputs, and what `Shows` can say.

| Started by | `on` | `address` | Inputs from | The answer |
|---|---|---|---|---|
| A page that opens | a `Screen` needs none | `"/notes/{id}"` | `path`, `query` | `layout`, not `answers` |
| A call over the web | `call` | `"PUT /notes/{id}"` | `path`, `query`, `header`, `body`, `cookie` | `Shows(call, status=200, body=Note)` |
| A command | `command` | `"tally FILE"`, where capitals mark an argument | `argument`, `input`, `environment` | `Shows(command, out=Exact("done"), exit=0)` |
| A message on a queue or a line | `line` | the place itself: `address = Events` | `message` | `Shows(line, settles="taken")` |
| The time of day | `clock` | a name for a person to read | nothing, or `message` for the time it was due | `says_nothing_on`, for nobody waits, or a line of the log, as in `Shows(command, out=...)` |
| A file that changes | `file` | the place itself: `address = CardFiles` | `message` | `says_nothing_on` |
| A row that changes | `store` | the place itself: `address = Notes` | `message` | `says_nothing_on` |
| Other code | `library` | `"money.parse_amount(text)"` | `argument` | `Shows(library, returns=Amount.cents)` |
| The app that starts | `machine`, or `host` for a plugin | `"starts"`, or `"loads"` | nothing | `gives = Goes(Cards)`, the first page |
| Any other name | the same surface | `"anything else"` | nothing | `gives = Shows(...)`. For a library it is `Shows(library)`, for the caller's own language reports the name |

An address that begins with `/` is one a person can type. When no page has the address `/`, the entry on `starts` says which page opens first. A page address of another form, such as `acme://tasks/{id}`, is a link that opens the app from outside. An app that does work before its first page has a core on `starts`, and each end opens the page: `runs = AddExample`, with `answers = {Added: Goes(Tasks), NotAdded: Goes(Tasks)}`. An entry has `gives` or `runs`, never both.

Some forms are easy to miss:

- **The names in an example are the book's own.** `Bid.at` below is a field `at` that this book's record `Bid` declares, as in `at = Field(str, drawn="clock", shape="2026-01-31T09:30:00Z")`. Only the names on the [words](words.md) page belong to the format.
- **An option of a command.** `From("argument", name="--month", of=Day.month)` takes a value. With a field of type `bool`, the option takes no value, and giving it means true. Without `exit`, a command ends with 0.
- **Standard input.** `From("input", of=Scan.content)` is the whole text a command is given. With a `name` on each, as in `From("input", name="tool_name", of=Call.tool)`, the text is one JSON object that holds them.
- **An id that grows.** Lists are often ordered by the id. `Field(str, drawn="random", shape="[0-9a-z]{20}", grows=True)` says that each one is greater than those before it, compared by its bytes.
- **A time of day.** The entry has `acts = (Act(clock, "at", at="03:10", zone="America/Toronto", missed="run once", does=Runs(Sweep, overlap="first")),)`. `missed` says what happens to a start the app was not there for: `run once`, `run each` or `skip`. A run may take the time, with `From("message", of=Run.due)`. `Run` is a record of this book, with `due = Field(str, shape=...)`. The value is the moment the start was due: 03:10, also when the app was down and starts the job at 07:00. A core that needs the time it really runs draws it, as rule 5 of [what comes out](#rules-for-what-comes-out) says.
- **One line for each room.** `at = At(line, "rooms/{room}")` names one line for each value of `room`. A move fills the blank from its `takes`, and a page fills it from its address. A read of a list with no such `takes` reads every value of the blank that is there, one row each.
- **A part of a message.** `From("message", name="tool_input.command", of=Call.command)` goes one name down at each dot. With no `name`, it reads the input's own name at the top.
- **The address of a call out.** The place says the first part as a `Setting`, and whose product answers: `at = At(call, base, product="Auth0")`. An address that is the same everywhere stands in the setting's `starts`. One that each environment has for itself has `missing`. The move's `takes` has the `method` and the `path`. The request goes to the two joined.
- **A game or a drawing.** `Drawn(units, marks=marks, width="544px", height="352px")` names a rule that gives each mark as `(id, left, top, width, height)`. The rule gets the records of the value drawn. An example writes a record as its fields in order. `Emit(page, motion=slide)` moves each mark from its old place to its new one. The rule `slide` gets `ms`, the time since the change, and `start` and `end`, one number of the mark before and after. It gives that number as it stands now. It is asked for left, top, width and height, one at a time. An `Act` on `frame` gives `ms`, the time since the last picture. A rule or a core with an input called `ms` gets it. A whole record may be held, as in `game = Held(Game, starts=Game(score=0, lives=3), until="page closes")`, and a rule gives the next one.
- **A window that closes itself.** `Emit(page, close_window=True)` closes it as its own button does. A core that an `Act` on `closes` starts ends before the app stops.
- **A name other code uses.** The address of a function is what callers write, with what they import it from. `Shows(library, error="NotAnAmount", raises=Exact("..."))` gives the name a caller catches and the words. In another language each name keeps its words and takes the form usual there. Leaving out an input with no `starts` is that language's own error.
- **A line of the log.** Every program has a standard output and a standard error, also a server or a job. `Shows(command, err=Exact("the table does not answer"))` writes one line there. An end that answers a caller and writes a line has both, in a tuple. A line that every call prints stands once in `adds`, as in `adds = (Shows(call, header={...}), Shows(command, out=Exact("{method} {path} {status}")))`. A part of it that nobody can know, such as how long the call took, is under `free`. A book with no such line means a program that writes nothing.
- **What the app keeps for itself.** `at = At(store)` is a place that only this app opens. The book never says where it is or what holds it, so the builder chooses. A table, a folder of pictures and a bucket are each a store. A place of whole files says their `type`, as in `At(store, type="image/jpeg")`. `lend` on it gives `address`, a link to the file as a text, and answers `nothing` when there is no file. `At(store, "each browser")` and `At(store, "each device")` are kept where the person is.
- **Data in a new app.** A new copy starts with every store empty. Commands of the book fill it, such as `notes add TITLE`, and they run the same core as the page or the call does. When the old app has no such command, the book names a new one all the same, and a story adds it to the old app first. Rows the old app makes by itself as it starts are made by an `Entry` on `machine` at `starts`, whose core adds nothing twice. Nobody opens the store of the old app. `World(fill={AddByCommand: (3, nth_title)})` runs the command three times, and `nth_title`, a rule of the same book, gives the inputs of each time.
- **A link to another company.** The company is a `Place` on `call`, and its address is a `Setting`: `at = At(call, company_address, product="Auth0")`. `Leads(SignInCompany, path="/authorize", query={...})` is a link to its page, or the `redirect` a call answers with. A page that sends the person there after a core has `on={Started: Goes(PayCompany, path="/pay", query={"order": Started.order})}`. `path` and `query` say what the link carries. The way back is a page or a call of this book. The `sends` of the place lists each request the company can send there. Each one has the path alone, such as `"/signed-in"`, and a capture. The method stands before the path only when two entries share that path: `sends = {"signed in": ("/signed-in", seen(...)), "gave up": ("/signed-in", seen(...))}`. A play picks one with `World(place={SignInCompany: "gave up"})`. A stand-in for the company then sends it, and gives back each value the app sent, such as `state`, as it went. A notice the company signed is sent as it was captured, with nothing changed. `Leads(ComesBack, base=own_address)` writes the whole address of that entry, as another company needs it. The address as a text, `Leads("/signed-in", base=own_address)`, is the same link, for an entry written further down. Without `base` the link is the path alone, `/signed-in`, also inside a body.
- **A page of a long list.** The move takes `after` and has `rows = Listed(Scan, of=ScansTable.folder, by="id up", most=20, after=PageOf.after)`. The caller sends the last id it got. An empty `after` starts at the first row.
- **How many at once.** `at_most = "10 at once"` on an entry holds for one running copy of the app.
- **One at a time over all copies.** `with Alone("clean up", across="every copy", waiting=0) as turn:` starts the turn. `turn.late` is true when another holds it. A name may carry a value, as in `Alone(f"match {id}")`. Each match then has its own turn.
- **A cookie.** It goes to the host of the app alone, for every path. When the app is met over a secure connection, the cookie goes over a secure one only. An app whose cookie differs writes the whole line as a `Set-Cookie` header.
- **An open line.** An `Act` on a line of a page, such as `Act(News, "message", ...)`, opens the line when the page opens and closes it with the page. After a drop it stays closed, unless `Act(News, "closes", ...)` runs a core whose move has `does = "open"`. A line to one person has that person in its address, as in `At(line, "players/{player}")`.

[Storage](example-storage.md) uses most of these in one book. [Situations](example-situations.md) shows forms for a page, such as a tick that goes back when the server refuses it.

## Rules for what is decided

1. **`run` goes from top to bottom.** `yield` starts one move and waits for its answer before the next line. Nothing runs side by side unless `ForEach` says how many at once. Between two moves stands plain Python, such as `str(count)` or an `if`. It has the meanings and the limits given under [rules for values](#rules-for-values).
2. **`return` is the end.** Each end is one of `results`. The answer leaves at that moment.
3. **A refused move stops nothing by itself.** The core reads `.refused` and decides. When the core does not look, it goes on.
4. **What was done stays done.** An earlier move is not taken back when a later one is refused. Only moves inside `Together` are kept or dropped as one. Kept or dropped holds for files too: a file that `Together` wrote is gone again when the row beside it is refused.
5. **A core that started runs to its end.** A caller who hangs up or leaves the page does not stop it. One thing stops it: the app itself stops, as when a window closes with `closes="stops the app"`. The moves done until then stay, and an unfinished `Together` leaves nothing.
6. **Two callers may be in the same core at once.** Nothing holds one back unless `Alone` does. Each move that writes a file or a row is one step. No other write of this app, from any copy, falls inside it, so a move with `only_if` looks and writes with nothing between.
7. **After the answer.** `AfterAnswer` starts its move once the answer has left. The caller never learns how it ended.

A core reads these from the answer of a move:

| Read | Gives |
|---|---|
| `.answer` | the name of the answer, as listed in the move's `answers`, such as `"written"` or `404` |
| `.refused` | true when that answer is marked `"refused"` or `refused(...)` |
| `.reason` | the words the place gave with its refusal |
| `.rows` | the list a read found, in order |
| `.title` and the like | each field the move `gives`, by its name |

A read of one thing answers `nothing` when it is not there. So does a write whose `rows` or `only_if` finds no row. A write that repeats a unique value answers `taken`. A call answers with its status number. The other names are the writer's own words.

## Rules for what comes out

1. **`answers` lists every answer.** An answer that is not listed counts as `None`, and so does no answer within `within`. The key `None` must be there.
2. **The value beside an answer says how it is known.** The writer picks the names of the answers of the app's own store, such as `added` or `one`. `nothing` is the name for no row. `seen(date, file)` means it was captured, and the file shows it whole. `"refused"` means the place said no, beside any name, as in `"nothing": "refused"`, and `refused(...)` says the same and keeps its reason. The name of another answer, such as `None: "off"`, means it counts as that one. `ours` means the app's own store or line answers, so there was nothing to capture.
3. **After `None`, nobody knows whether the write was made.** The core decides what to say.
4. **A name in a place matters when someone else reads it.** A file, a line or a call that a person or another program also uses keeps its path and the names of its fields. `read_by` says who that is, and `sample` shows the types and the shape. In a store only the fields matter, and the builder names them. On a store, `read_by` names another app whose book uses this same place, so the two are built to agree. A program with no book gets a file, a line or a call. A real file stands at each path that `sample` and `seen` name.
5. **A field the app fills by itself is `drawn`.** The move that adds the record makes the value and gives it back, as in `kept.id`. Its form is fixed, and the value is not. The kinds are `uuid 4`, `uuid 7`, `ulid`, `counted` (1, 2, 3 and on), `clock` (the time now, in `shape`) and `random` (letters drawn in `shape`). A core that needs the value before the write asks for it: `now = yield Bid.at` reads the clock once, and the same `now` then goes to each move. No core gets the time in another way. The value is made once per `yield`, so each try under `Again` sends the same one.
6. **`takes` is what the move sends, and `gives` is what comes back.** The core hands each value over by its name, as in `AddLine(name=name)`. A field that no name of the core matches, such as a `Setting`, is filled by itself. A move that writes a record also gets each field of that record the core names, listed in `takes` or not. A move with no `rows` works on the row whose unique field equals the one in `takes`. A fact under `takes` that is no field, such as `"otherwise": False`, is an argument of the library, sent as it stands. A table inside `takes`, as in `"message": {"turn": Match.turn}`, is sent with that shape, and each field in it is handed over by its own name, `turn`. `{key}` in a text is filled with the input of that name. `gives` pairs a place in the answer, such as `body` or `rows`, with the fields found there. The core reads each field straight from the answer, as in `who.person`. `rows` says which rows a move touches. `changes` says which fields it writes, and no other field changes. `only_if` compares a field of the row with a field the move takes, as in `Lots.high < Offer.cents`. For more than that it names a rule, which gets the row's fields and the move's `takes` by name. Two inputs of one name would clash, so the incoming one gets another, such as `wanted`.
7. **A list has one order.** `Listed(by=...)` gives it, and `ties` settles two equal rows. `of` picks the rows. `of=Messages.room` keeps the rows of the room that the move takes.
8. **A copy is not the truth.** A place with `copy_of` holds a copy. `refreshed` says when it is made again.
9. **A file that is not there, or cannot be read, has an answer.** A read answers `nothing` or `damaged`. One damaged file makes a read of the whole list `damaged`, unless the place says `damaged = "skipped"`. A write makes the missing file, and leaves the damaged one as it is, unless the place says `absent = "skipped"` or `damaged = "replaced"`.
10. **A queue does what `settles` says.** `taken` removes the message. `again` leaves it for another try, as many times as the queue's `tries`. `set aside` moves it at once to the place named by `then`, with no other try.
11. **A database may act by itself.** An entry whose `address` is a table says it, with `Act(Notes, "deletes", does=Runs(EraseComments, overlap="both, as asked"))`. It happens inside the write that caused it, and is refused with it.

## Rules for a page

1. **`layout` holds all that stands on the page.** A part that is not in it is not shown. A part may show a held value, a field that a `Loads` gives, or a field of the last Result. Parts stand in the order written. Fixed words go straight into a part, as in `Text("No comments yet.")`, and `{name}` in them is filled like any other text. The name in the browser's tab is `head`, and a page without it shows its address there.
2. **`When` and `ByKind` choose.** A part inside `When(condition, part)` stands there only while the condition holds. Its room closes when it goes.
3. **A part that shows a field follows it.** When the value changes, the part changes at once. A box follows a `Held` value: what the person types is in the held value and in no record until a save.
4. **A `Held` value belongs to the page.** It begins at `starts` and is lost at `until`. A stored field changes only through a core. `Sets(Item.bought)` in an act changes the page's own copy of that field. While a `Runs` of that act is under way, no load replaces it. The first load asked for after it ends does. Another value in a `{blank}` of the address is another page, and starts anew. A changed query is the same page, and each `Loads` that takes the changed value runs again.
5. **`overlap` says what a second start does, and each `Runs` and `Loads` says it.** A start for another row is a second start too. `newest` forgets the first one's end. `first` ignores the second. `both, as asked` runs them one after the other. A core that writes starts only when the one before has ended, so with `newest` each write still happens.
6. **`Loads` starts when the page opens.** `.waiting` is true while any run is under way, a second read too. The rows of the last read stay on the page meanwhile. Before the first read ends there are no rows, so a part that shows one of its fields is not there, and a `ByKind` on it shows nothing. What stands there instead is written with `When`.
7. **Each control has an `Act`.** `does` lists what happens, in order. `on` says what follows each end of the core it runs. `Goes` in it names a page of the book. The first `Act` that fits an event wins, and an event with none does nothing. So Enter in a text box does nothing until an `Act` with `key="Enter"` says what it does.
8. **A list shows the rows of the last list that came.** One record that comes alone changes the row with the same `unique` value, and adds none. A row leaves when the list is read again without it: `on={Archived: items}` runs the `Loads` named `items` again when the core ends in `Archived`. When two loads bring a list of the same record, the page names one, as in `Listed(load.result.items)`.
9. **The back button has a use without an act.** On a page or a phone screen with no `Act(page, "back")`, it goes to the entry before in the history. On the first one it leaves the app, as the browser or the phone does by itself.
10. **A saved value comes back.** A page that changes a place says when it reads it again. Nobody writes the way back by hand: the check works it out, and read-back lists what it tells.
11. **The look is a picture and measures.** Look keeps colours, type and spacing. The layout says which part stands where.

## Rules for values

A function under `@rule` is written in Python and means the same in any language. A builder writes it again and runs its examples. These meanings of Python are the ones other languages often change:

| In a rule | Means |
|---|---|
| `round(2.5)` | 2: a half goes to the even neighbour |
| `-7 // 2` | -4: rounds down |
| `-7 % 2` | 1: takes the sign of the divisor |
| `int` | a whole number with no limit |
| `float` | a 64-bit number of the usual standard. An amount of money is an `int` of its smallest coin, or a text such as `"20.00"` |
| `len(text)`, `text[:3]` | count code points, not bytes and not what the eye sees as one letter |
| `text < other` | compares code points, so `Z` comes before `a` |
| `.strip()`, `.upper()` | follow Unicode, not only the English letters |
| `sorted(...)` | keeps equal items in the order they came |
| a `dict` | keeps the order its names were put in |
| `None` | nothing. It is neither 0 nor an empty text |

A rule may use these libraries only: `re`, `math`, `struct`, `json`, `base64`, `hashlib`, `datetime`, `decimal`, `zoneinfo`, `unicodedata` and `urllib.parse`. What the language has without an import is allowed too, such as `str`, `int`, `min` and a text in the form `f"{count}h"`. It never reads the clock, a file or the network, because each value it uses is handed to it. An input written as `ends: Lot.ends` takes the shape and limits of that field, so the check tries only values that can come. An input with no field is tried with an empty text, zero and other odd values. A record handed to a rule gives its fields by name, as in `unit.x`, and in the order written, as in `(7, 0, 2, 1, 9)`. A core or a rule makes one with its names, as in `Unit(id=7, x=0)`. A rule that `Sets` or `with_` names gets what the event gives, the values of the page and the inputs of the core, each by its name.

A few forms are the same in every book:

- **A time** is a number and a unit, such as `"5 seconds"`, or `"no limit"` for a wait that never ends.
- **A path of a file** that begins with neither `/` nor `~` starts at the folder the program was started in.
- **A text file** is UTF-8, and each line ends with one line feed, unless its place says otherwise. A printed line ends the same way.
- **`body=Note`** is a JSON object with each field of `Note` under its own name. `body={"error": ...}` lists the names. A field with no value is there as `null`. A body sent and a body received are read the same way. Only a `header` with another `content-type`, such as `application/x-www-form-urlencoded`, makes it a form.
- **A size** on a screen is `px` for the web and a desktop window, and `dp` on a phone. A window's is written `"900 x 640"`.
- **`Between(1, 3)`** as a wait is a number of seconds, drawn anew each time, and may be a fraction.
- **An empty list** is an empty list. It is never missing. A command that prints one line for each row prints nothing for it, unless `empty` says a text.
- **`{name}` in `Exact`**, and in the words of a part such as `Text("Score {score}")`, is filled with that input or field, as text, with nothing added.

## What a condition can read

A condition is written with `>`, `<`, `.is_(...)`, `&`, `|` and `~`. A field that holds yes or no is asked with `.is_(True)` or `.is_(False)`. A field of an end is read from its Result, as in `Found.count > 2`, once `run.gives(Found)` holds. Each word below can be read in one:

- **`Field`.** `changed`, `count`.
- **`Held`.** `changed`, `count`, `empty`.
- **`Setting`.** `given`.
- **`Listed`.** `count`, `empty`, `top`, `bottom`.
- **`Alone`.** `late`.
- **`Until`.** `late`.
- **`Runs`.** `waiting`, `result`.
- **`Loads`.** `waiting`, `result`.
- **Any part.** `visible`, `focused`, `value`, `chosen`, `position`, `playing`, `selection`, `width`, `height`.
- **`window`.** `width`, `height`, `place`, `focused`, `work_area`, `colours`, `language`, `touch`, `printing`, `visible`.
- **`window.visible`** is false while another tab covers the page or the window is minimised.
- **A `Runs` or a `Loads`.** `run.waiting.over("0.3 seconds")` is true when it has run that long. `run.gives(Found)` is true when its last end was `Found`.

## What the check refuses

Each line the check prints names the part of the book and what it leaves unsaid. A book with nothing left to say prints `clean`. Five words tell which look found it:

- `try`: a word, a value or an argument the format does not have.
- `effects`: a page, a control or a move that leaves something unsaid.
- `links`: a value nobody gives, or one stored and never read.
- `rules`: a rule used outside `rules/` that stops on an input its fields allow. It must give a result or `None`. A rule that only other rules use gets what they hand it, so it is not tried and needs no `try`.
- `trip`: a saved value whose way back to the screen is not said, such as a page that saves and never reads again.

A writer runs the check, and a builder can trust that a book passed it. It refuses:

- a word, an argument or a fact that is not on the [words](words.md) page
- a sentence where a value belongs
- a rule with no example, or with an example it does not give
- a rule that reads the clock, a file or another library
- a rule that nothing uses
- a rule with over 3000 letters of examples. Give the smallest sample that shows each case, and give a sample that several rules share its own file in `rules/`
- a file with two items, one with the wrong name or in the wrong folder, and one that nothing uses
- an entry that `service.py` does not list
- a Result that an entry does not answer
- a move with no word for no answer
- an input with no word for a missing or wrong value, in `takes` or in `with_`
- a `wrong` end that the page neither shows nor lists under `says_nothing_on`
- an address whose blank nobody fills
- a surface with no entry for `anything else`
- a control that does nothing, or a core nothing starts
- a stored field that nothing reads, on any page or by any named reader
- a stored record that no command adds. Three kinds are free of this: one that only the start of the app adds, a record kept at each person's browser or device, and one that ends by itself, as in `At(store, keeps="8 hours")` or `keeps="until the server stops"`. The time counts from the moment the row was added
- a place on `call` whose address is not a `Setting`, and one on `call` or `cloud` with no `product`
- an address of this app given to a company whose `sends` says nothing about it
- a shared point nobody answers, a `Body`, `Options` or `Origins` that leaves one of its facts out, and a start, stop, setting or log line that is neither written nor under `without`
- an end under `unplayed` with no reason, or one the entry does not have
- a store with a `product` and no `shared_with`, or the reverse
- a store with a name or a path, and a written file with no `read_by`
- a value a core reads that no move gives
- a link to an outside address that no `Place` stands for
- an app where nobody says which page opens first
- a cookie with no word for its value, how long it lasts, or who may read and send it
- a value written one way and read back another
- a list with no order
- a rule on an event that asks for a value the event does not give
- a `Runs` or a `Loads` with no `overlap`
- two loads of one list, where the page does not name the one it shows
- a move inside `Together` that cannot be taken back, such as a call
- an `add` under `Again` with no word for `taken`
- a read, or a write with a condition, with no word for `nothing`

The check looks at the names of sample files and never opens them. The writer makes sure that a real one stands at each path.
