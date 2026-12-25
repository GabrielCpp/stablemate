# Example: board

A page that follows a gesture, saves a draft by itself and drives another program is said with acts, held values and places.

A person drags cards between columns and types a draft that saves itself. The app also presses a button in a program made by somebody else. Each of these tempts a writer to fall back on a sentence, which no play can check.

## The book

`service.py`

```python
from ostler.words import *
from .shared.every_command import EveryCommand
from .shared.signed_in_only import SignedInOnly
from .entries.sign_in import SignIn
from .entries.board import Board
from .entries.listens import Listens
from .entries.export import Export
from .entries.ask_cards import AskCards
from .entries.anything_else import AnythingElse
from .entries.no_such_page import NoSuchPage

class WiderService(Service):
    """A board of cards that a person drags, filters and opens."""
    entries = (AskCards, SignIn, Board, Listens, Export, AnythingElse, NoSuchPage)
    shared = (SignedInOnly, EveryCommand)
    without = {"stop": "a card that is saved is kept before it is answered",
               "logs": "it prints no line while it runs"}
```

`entries/ask_cards.py`

```python
class AskCards(Entry):
    on = command; address = "ask"; runs = AskSlowly
    takes = {"cards": From("argument", name="card", of=[Card.key], starts=())}
    answers = {Done: Shows(command, exit=0), Late: Shows(command, err=Exact("The worker did not answer."), exit=1)}
```

`entries/sign_in.py`

```python
class SignIn(Screen):
    address = "/sign-in"; layout = Column(Heading("Sign in"))
```

`entries/board.py`

```python
@rule(((0, "to do"), "to do"), ((400, "to do"), "doing"), ((30, "to do"), "to do"), ((150, "to do"), "to do"), ((151, "to do"), "doing"))
def column_after(dx, column: Card.column):
    """Every 300 pixels to the right is one column further."""
    columns = ("to do", "doing", "done")
    return columns[min(2, max(0, columns.index(column) + round(dx / 300)))]

@rule(((0,), 0), ((120,), 120), ((-40,), -40), ((900,), 600))
def follows(dx):
    """A card follows the pointer, and never further than two columns."""
    return max(-600, min(600, dx))

class Board(Screen):
    address = "/board"
    cards = Loads(OpenBoard, overlap="newest")
    saving = Runs(SaveDraft, overlap="newest")
    moving = Runs(MoveCard, overlap="both, as asked", with_={"key": Card.key, "column": column_after})
    menu_open = Held(bool, starts=False, until="page closes")
    offline = Held(bool, starts=False, until="page closes")
    offset = Held(int, starts=0, until="page closes", per=Card.key)

    menu = Button("Menu")
    box = TextArea(name="Draft")
    card = Group(Text(Card.key), left=offset)
    layout = Column(
        When(offline, Status("You are offline")),
        Row(menu, When(menu_open, Over(Link("Sign in", goes=Goes("/sign-in", history="add"))))),
        When(window.width >= 900, box),
        Grid(
            Column(Heading("To do"), Each(Listed(Card, of=Card.column.is_("to do"), by="key up", text="letters"), card)),
            Column(Heading("Doing"), Each(Listed(Card, of=Card.column.is_("doing"), by="key up", text="letters"), card)),
            Column(Heading("Done"), Each(Listed(Card, of=Card.column.is_("done"), by="key up", text="letters"), card)),
            columns=3, least="300px"))
    says_nothing_on = (Done, BoardFound, Late)
    acts = (
        Act(menu, "press", does=Sets(menu_open)),
        Act(page, "key", key="Escape", when=menu_open, does=Sets(menu_open, to=False)),
        Act(page, "leaves", does=saving),
        Act(box, "pause", after="0.8 seconds", does=saving),
        Act(page, "offline", does=Sets(offline, to=True)),
        Act(page, "online", does=Sets(offline, to=False)),
        Act(card, "drag", does=Sets(offset, to=follows)),
        Act(card, "drop", does=(moving, Sets(offset, to=0)), on={Done: cards}),
        Act(clock, "every", every="30 seconds", when=window.visible, does=saving))
```

`entries/listens.py`

```python
port = Setting(int, sources=("--port", "ACME_PORT", "acme.toml"), starts=8080)

class Listens(Entry):
    """The server starts."""
    on = machine; address = "starts"; runs = SaveDraft
    answers = {Done: Shows(machine, listens=port)}
```

`entries/export.py`

```python
class Export(Entry):
    on = command; address = "export"; runs = ExportDrawing
    answers = {Exported: Shows(command, exit=0), NotExported: Shows(command, err=Exact("Not exported."), exit=1)}
```

`entries/anything_else.py`

```python
class AnythingElse(Entry):
    """No word, another word, or an option not listed above."""
    on = command; address = "anything else"
    gives = Shows(command, err=Exact("usage: board export"), exit=2)
```

`entries/no_such_page.py`

```python
class NoSuchPage(Screen):
    address = "anything else"
    open_to = "everyone"
    layout = Column(Heading("There is no such page."))
```

`shared/signed_in_only.py`

```python
class SignedInOnly(Around):
    entries = (Board,)
    open_to = SignedIn
    answers = {NotSignedIn: Goes(SignIn, back_to="here")}
```

`shared/every_command.py`

```python
class EveryCommand(Around):
    """How the options of each command are read."""
    entries = "all"; on = command
    again = "last"
    options = Options(unknown="anything else", equals="read")
```

`core/ask_slowly.py`

```python
class AskSlowly(Core):
    """Waits for the worker, then asks about four cards at a time."""
    results = (Done, Late)
    def run(self, cards: [Card.key]):
        with Alone("worker", within="5 seconds", across="app", waiting=8) as turn:
            if turn.late:
                return Late()
            up = yield Until(Ping(), every="1 second", within="60 seconds")
            if up.late:
                return Late()
            yield Wait("2 seconds", "5 seconds")
            asked = yield ForEach(cards, Ask, at_most=4)
        return Late() if asked.refused else Done()
```

`core/check_sign_in.py`

```python
class NotSignedIn(Result): pass

class SignedIn(Result): pass

class CheckSignIn(Core):
    results = (SignedIn, NotSignedIn)
    def run(self): return SignedIn()
```

`core/done.py`

```python
class Done(Result): pass
```

`core/export_drawing.py`

```python
class Exported(Result): pass

class NotExported(Result): pass

class ExportDrawing(Core):
    results = (Exported, NotExported)
    def run(self):
        pressed = yield PressExport()
        return NotExported() if pressed.refused else Exported()
```

`core/late.py`

```python
class Late(Result): pass
```

`core/move_card.py`

```python
class MoveCard(Core):
    results = (Done, Late)
    def run(self, key: Card.key, column: Card.column):
        saved = yield SaveColumn(key=key, column=column)
        return Late() if saved.refused else Done()
```

`core/open_board.py`

```python
class BoardFound(Result): cards = [Card]

class OpenBoard(Core):
    results = (BoardFound, Late)
    def run(self):
        read = yield ReadCards()
        return Late() if read.refused else BoardFound(cards=read.body)
```

`core/save_draft.py`

```python
class SaveDraft(Core):
    results = (Done,)
    def run(self): return Done()
```

`places/ask.py`

```python
class Ask(Move):
    to = Worker; does = "run"; takes = {"arguments": ("ask", Card.key)}
    within = "20 seconds"
    answers = {0: seen("2026-12-01", "captures/ask.txt"), None: "refused"}
```

`places/other_app.py`

```python
class OtherApp(Place):
    """The window of the program this app drives."""
    at = At(screen, "Drawing")
```

`places/ping.py`

```python
class Ping(Move):
    to = Worker; does = "run"; takes = {"arguments": ("ping",)}
    within = "1 second"
    answers = {0: seen("2026-12-01", "captures/ping.txt"), None: "refused"}
```

`places/press_export.py`

```python
class PressExport(Move):
    to = OtherApp
    does = "press"
    within = "5 seconds"
    takes = {"part": Exact("Export"), "channel": "mouse"}
    answers = {"pressed": seen("2026-12-01", "captures/export.png"), None: "refused"}
```

`places/read_cards.py`

```python
class ReadCards(Move):
    to = Server; does = "send"; within = "10 seconds"
    takes = {"method": "GET", "path": "/cards"}; gives = {"body": (Server.key, Server.column)}
    answers = {200: seen("2026-12-01", "captures/cards.json"), None: refused()}
```

`places/save_column.py`

```python
class SaveColumn(Move):
    to = Server; does = "send"; within = "10 seconds"
    takes = {"method": "PUT", "path": "/cards/{key}", "body": {"column": Card.column}}; changes = Server.column
    answers = {204: seen("2026-12-01", "captures/moved.txt"), None: refused()}
```

`places/server.py`

```python
tracker = Setting(str, sources=("TRACKER_ADDRESS",), starts="https://tracker.example.com")

class Server(Place):
    at = At(call, tracker, product="Acme Tracker"); signed_by = "nobody"; key = Keeps(Card.key, "key"); column = Keeps(Card.column, "column"); sample = "captures/cards.json"
```

`places/worker.py`

```python
class Worker(Place):
    at = At(command, "worker")
```

`values/card.py`

```python
class Card(Record):
    key = Field(str); column = Field("to do", "doing", "done", other="to do")
```

## What to notice

- **Any event can start an act.** A pause in typing, the page that closes, a lost network and every 30 seconds are events like a press. `when` limits an act, and the first that fits wins.
- **A gesture is a value that changes.** `follows` is a rule from the distance moved to where the card sits. `dx` is a fact the drag gives. Each card has its own `offset`.
- **What the page remembers is `Held`.** `until` says when it is forgotten: when the page closes, after 5 seconds, or when the app stops.
- **One at a time, with an end to the wait.** `Alone` holds others back for 5 seconds, then `turn.late` is true.
- **Another program is a place.** The move finds a part by its name and presses it with the mouse, because the other side can notice the difference.
- **A captured screen of that program is an example** of the rule that reads it.
- **`Around` puts one door before the page** and says where a person with no sign-in goes.

## What each control leads to

The check works this out from the book:

```text
SignIn

Board
  opens
      runs OpenBoard
        send Server
  menu · press
      Sets menu_open
  page · key Escape
      Sets menu_open to False
  page · leaves
      runs SaveDraft
  box · pause
      runs SaveDraft
  page · offline
      Sets offline to True
  page · online
      Sets offline to False
  card · drag
      Sets offset
  card · drop
      runs MoveCard
        send Server: changes column
          read back on Board: when the save ends
      Sets offset
      then Done: Loads OpenBoard
  clock · every
      runs SaveDraft

NoSuchPage
```
