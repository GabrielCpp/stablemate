# Three layers

A book says each feature in three layers, what goes in, what the core decides and what comes out, with one item in each file.

An agent rebuilds an app from its book. It must know what is on the page and in which order, what each value is filled from, what a wrong entry shows, and what is stored. Today a book names the parts of a screen and says that a state changed. The layout, the exact values stored and the value shown again sit in sentences no play checks.

```text
service.py            lists every way in
entries/              what goes in: screens, calls, commands, messages, clock
  ticket_page.py
core/                 what is decided
  open_ticket.py
  rename_ticket.py
places/               what comes out: database, disk, other companies' services
  tracker_ticket.py
  send_title.py
values/               the fields all three share
  ticket.py
```

The [folder](folder.md) page shows a whole book and says where each item goes. Here the files of one feature are shown together, layer by layer, with their imports left out.

The arrows go one way. An entry runs a core. A core asks for moves. A move changes or reads a place. How a saved value is met again follows from the three, and read-back shows it. The example is a ticket whose title a person edits.

## The fields

```python
class Comment(Record):
    author = Field(str)
    text = Field(str)

class Ticket(Record):
    key = Field(str)
    title = Field(str)
    status = Field("To do", "In progress", "Done", other="as it is")
    comments = Field([Comment])
```

Every layer points at these fields. That is what lets a check follow one value from a text box to a stored field and back to a page.

## What goes in

An entry says who may use it, what it takes, and what it shows for each answer of the core.

```python
class TicketPage(Screen):
    """One ticket, opened from the list or by its address."""
    address = "/tickets/{key}"
    open_to = "everyone"
    takes = {"key": From("path", of=Ticket.key)}
    ticket = Loads(OpenTicket, overlap="newest")
    renaming = Runs(RenameTicket, overlap="first", with_={"shown": Ticket.title})
    editing = Held(bool, starts=False, until="page closes")
    typed = Held(Ticket.title, starts="", until="page closes")

    title = Heading(Ticket.title)
    status = Badge(Ticket.status)
    edit = Button("Edit title")
    box = TextBox(typed, name="Title", off=renaming.waiting)
    required = Alert("A title is required.")
    not_saved = Alert("Title not saved: {reason}")
    unsure = Note("Saved, but could not be read again.")
    comment = Group(Text(Comment.author), Text(Comment.text))

    layout = Column(
        When(ticket.waiting, Status("Loading {key}")),
        When(ticket.gives(NoTicket), Alert("There is no ticket {key}.")),
        When(ticket.gives(Unreachable), Alert("The tracker cannot be reached.")),
        When(ticket.gives(TicketFound),
            Row(When(editing, box, otherwise=(title, edit)), Space(), status, sticks="top"),
            When(renaming.gives(TitleRequired), required),
            When(renaming.waiting, Status("Saving")),
            When(renaming.gives(NotSaved), not_saved),
            When(renaming.gives(NotReadAgain), unsure),
            Heading("Comments"),
            Column(Each(Listed(Ticket.comments, by="as given"), comment, empty=Paragraph("No comments yet.")),
                   height="the rest", scrolls="down")))

    shut = (Sets(editing, to=False), Focus(edit))
    says_nothing_on = (Unchanged,)
    acts = (
        Act(edit, "press", does=(Clears(renaming), Sets(typed, to=Ticket.title), Sets(editing, to=True), Focus(box, select="all"))),
        Act(box, "type", does=(Sets(typed), Clears(renaming))),
        Act(box, "key", key="Enter", does=renaming,
            on={TitleRequired: Focus(box, select="as it was"), NotSaved: Focus(box, select="as it was"), Unchanged: shut,
                NotReadAgain: shut, Renamed: shut}),
        Act(box, "key", key="Escape", does=(Clears(renaming), *shut)))
```

- **Layout.** `Column` and `Row` hold the parts in the order a person meets them. A part with no place in the layout is refused.
- **Who may open it.** `open_to` is `"everyone"`, or the Result that lets a person in, such as `SignedIn`. Each other end of that core is one more thing the page shows.
- **Conditional parts.** `When` names the condition: a core is waiting or gave one result, or the page holds a value. Every result shows a part, does something, or is listed under `says_nothing_on`. A missing loading or failed state is refused.
- **Parts filled from stored data.** A part holds a field, such as `Heading(Ticket.title)`. A result brings it: `TicketFound` carries a whole `Ticket`, and `Renamed` carries its title. The page shows what the last result brought, and keeps it while a new read is under way. When two `Loads` of one page bring the same field of the same record, the part shows the value that came last. A part that must follow one of them names it, as in `mine.result.cards`. `Each` says what an empty list shows, and `Listed` gives the order.
- **Form validation.** The rule lives once, in the core. A limit lives on its field and its message on the answer. Where two limits can fail together, the answer says which message shows. The entry says when it runs, where its message shows, what clears it and where the focus goes. In a text box it also says what is selected. A form that checks in the page and again on the server names both, because a person meets them at different moments.
- **A part that is off** hears no event and keeps the focus. While a title is being saved, Escape and Enter do nothing.
- **Going to another page** closes this one, so the open box and its text are gone on return. A save already sent still runs to its end.
- **What a page remembers.** `Held` is a value the page keeps and no place does, such as the title while it is typed. It says when the page forgets it.
- **What a core gets.** Each input has the name of a blank in the address or of a value the page holds. Any other is named under `with_`.
- **Text on a part is the text shown**, letter for letter. `{name}` stands for a field.
- **Look.** Colours, type and spacing stay in the look. The layout says what is there, and the look says how it is drawn.

An entry with no screen has the same shape. A call takes a request and answers. A command takes arguments and prints. A message or the clock starts a core and shows nothing.

## What is decided

The core holds rules and no word about screens, databases or tools.

```python
class TitleRequired(Result): pass
class Unchanged(Result): pass
class NotSaved(Result): reason = Field(str)
class Renamed(Result): title = Ticket.title
class NotReadAgain(Result): title = Ticket.title
class TicketFound(Result): ticket = Ticket
class NoTicket(Result): pass
class Unreachable(Result): pass

@rule(
    (("Fix login page",), "Fix login page"),
    (("  Fix login page ",), "Fix login page"),
    (("Fix\nlogin",), "Fixlogin"),
    (("   ",), ""),
    (("\ufeffFix",), "\ufeffFix"),
)
def clean_title(typed):
    """Line breaks go first, then the spaces around. The rest stays as typed, unseen marks too."""
    return typed.replace("\r", "").replace("\n", "").strip()

class RenameTicket(Core):
    """Gives a ticket another title."""
    results = (TitleRequired, Unchanged, NotSaved, Renamed, NotReadAgain)
    def run(self, key: Ticket.key, typed: Ticket.title, shown: Ticket.title):
        title = clean_title(typed)
        if not title:
            return TitleRequired()
        if title == shown:
            return Unchanged()
        sent = yield SendTitle(key=key, title=title)
        if sent.refused:
            return NotSaved(reason=sent.reason)
        read = yield ReadTicket(key=key)
        if read.refused or read.answer == 404:
            yield CopyTitle(key=key, title=title)
            return NotReadAgain(title=title)
        yield CopyTitle(key=key, title=read.title)
        return Renamed(title=read.title)

class OpenTicket(Core):
    """Reads one ticket."""
    results = (TicketFound, NoTicket, Unreachable)
    def run(self, key: Ticket.key):
        read = yield ReadTicket(key=key)
        if read.refused:
            return Unreachable()
        return NoTicket() if read.answer == 404 else TicketFound(ticket=read)
```

- **A [rule](formula.md) has examples.** They run when the book is checked, so a wrong rule is caught before any play.
- **`yield` asks for a move.** The order of the moves is the order the outside sees. A failure between two of them is one more case, read straight from the code.
- **The cases are worked out.** Each move succeeds, is refused or gets no answer. The check lists every path and its result.
- **What cannot be written as a rule is handed over.** Trained weights, a prompt, a table of measured numbers or a drawing is a file beside the core, named by it. A result that never repeats names a judge and the score it must reach.

## What comes out

A place is somewhere a value stays. A move writes to it or reads from it.

```python
tracker = Setting(str, sources=("TRACKER_ADDRESS",), starts="https://tracker.example.com")
token = Setting(str, sources=("TRACKER_TOKEN",), secret=True,
                missing=Exact("TRACKER_TOKEN is not set."))

class TrackerTicket(Place):
    """The ticket as the tracker keeps it. This one is the truth."""
    at = At(call, tracker, product="Acme Tracker")
    signed_by = Signed(token, whose="the app", header="Authorization: Bearer {value}")
    key = Keeps(Ticket.key, "key")
    title = Keeps(Ticket.title, "fields.summary")
    status = Keeps(Ticket.status, "fields.status.name")
    comments = Keeps(Ticket.comments, "fields.comment.comments")
    author = Keeps(Comment.author, "fields.comment.comments.*.author.displayName")
    text = Keeps(Comment.text, "fields.comment.comments.*.body")
    sample = "captures/ticket.json"

class TicketFile(Place):
    """A copy on the person's disk."""
    at = At(file, "~/acme/tickets/{key}.json")
    copy_of = TrackerTicket
    read_by = "the person's own tools"
    sample = "captures/ticket-file.json"
    others = "kept"
    absent = "made"
    damaged = "left"
    title = Keeps(Ticket.title, "title")

class SendTitle(Move):
    to = TrackerTicket
    does = "send"
    takes = {"method": "PUT", "path": "/issue/{key}", "body": {"fields.summary": Ticket.title}}
    changes = (TrackerTicket.title,)
    within = "10 seconds"
    answers = {204: seen("2026-12-01", "captures/renamed.json"),
               400: refused(seen("2026-12-01", "captures/refused.json"), reason="errorMessages.0",
                            otherwise=Exact("the tracker gave no reason")),
               None: refused(reason=Exact("the tracker did not answer"))}

class CopyTitle(Move):
    to = TicketFile
    does = "write"
    within = "2 seconds"
    changes = (TicketFile.title,)
    answers = {"written": seen("2026-12-01", "captures/ticket-file.json"), None: "ignored"}

class ReadTicket(Move):
    to = TrackerTicket
    does = "send"
    takes = {"method": "GET", "path": "/issue/{key}"}
    within = "10 seconds"
    gives = {"body": (TrackerTicket.key, TrackerTicket.title, TrackerTicket.status, TrackerTicket.comments)}
    answers = {200: seen("2026-12-01", "captures/ticket.json"),
               404: seen("2026-12-01", "captures/no-ticket.json"), None: refused()}
```

- **Each stored field has its path.** The path is a key in a file or a field of another company's answer. A person or another program reads it there, so a rebuilt app keeps it. `sample` is a real one, and it gives the type and the shape of all the rest. What only the app opens is a store, and it has no path and no name. The builder chooses what holds it. `others` says what a write does to what the book does not name. A dot goes one name down, `0` is the first item of a list, and `*` is every item.
- **A value outside its list has an answer.** `status` names three values, and the tracker may one day send a fourth. `other` says that the page shows it as it is.
- **A call says whose secret it carries.** `signed_by` names the setting that holds the secret, or says `"nobody"`. The secret itself never enters the book.
- **A file may be missing or damaged.** `absent` and `damaged` say what a write then does. Here a missing file is made, and one that cannot be read is left as it is. These two are also what a place means when it says nothing.
- **One place is the truth.** Any other is a `copy_of` it, and says who reads it.
- **Each move says what no answer does.** `None` is the case where nothing came back, after the time `within` gives. An answer the move does not list counts as `None`. `refused` marks an answer that says no, and says where its reason stands. `otherwise` is the text shown when the answer gives none.
- **A message sent is a place too.** A mail, a queue or a log line keeps what was sent, with its exact content.

## What each control leads to

A reader asks what a button does all the way to the disk. Nobody writes that down, because it follows from the three layers. `ostler book explain MODULE TicketPage` prints it, and then what a person meets after each kind of save:

```text
TicketPage
  opens
      runs OpenTicket
        send TrackerTicket
  edit · press
      Clears renaming
      Sets typed
      Sets editing to True
      Focus box
  box · type
      Sets typed
      Clears renaming
  box · key Enter
      runs RenameTicket
        send TrackerTicket: changes fields.summary
          read back on TicketPage: when the save ends
        send TrackerTicket
        write TicketFile: changes title
      then TitleRequired: shows required
      then NotSaved: shows not_saved
      then NotReadAgain: shows unsure
      then TitleRequired: Focus box
      then NotSaved: Focus box
      then Unchanged: Sets editing to False; Focus edit
      then NotReadAgain: Sets editing to False; Focus edit
      then Renamed: Sets editing to False; Focus edit
  box · key Escape
      Clears renaming
      Sets editing to False
      Focus edit

NoSuchPage
```

The same pass refuses a book that leaves one of these unsaid:

- a part with no place in the layout
- a control nobody explains
- a result nothing shows
- a value the page holds and never uses
- a change the page shows and never reads again
- a field no result brings, or an input nobody gives
- a core nothing starts
- a call with no longest wait, or a place with no sample of what it stores
- a page that does not say who may open it, or a call that does not say whose secret it carries
- a stored record that no command adds, unless only the start of the app adds it, it ends by itself or stays at each person's device, so a new copy of the app could never hold one
- a store with a name or a path, or a value outside its list with no answer
- a refusal with no text for a missing reason, or a text box that gets the focus with nothing said of the cursor
- a file written with nothing said of a file that is not there, or of one it cannot read
- a place nothing reaches, or one that is written and that nobody reads

An exact line is not enough without this pass. A rule can be right, with its examples, and be attached to nothing.

## What real apps ask beyond the ticket

Real apps need more than the ticket shows. Four needs change how a value is made or written, and stand here. Gestures and driving other programs stand in the [board](example-board.md), rules shared by many pages in [sharing](sharing.md), and whole books of other kinds of app in the [examples](../SKILL.md#the-examples).

- **How a value is written.** One amount reads `1,234.56 $` on a page and `1 234.56 $` in a document. The part names a rule with examples: `Text(Order.total, written=amount_on_screen)`.
- **The exact order of a list.** "10" sorts before "2" in one store and after it in another. `Listed` names the field, how text compares, and what settles a tie. A list the app leaves in no order says so.
- **Chance.** A result drawn from a seed is exact only when the order of the draws is kept. `Seeded` names the generator and the seed, and a rule gets its numbers in the order it uses them.
- **Another company's engine.** A model's words or a toolkit's drawing cannot be written down. `Engine` names the version it rests on, and the score that says a new one is as good.
