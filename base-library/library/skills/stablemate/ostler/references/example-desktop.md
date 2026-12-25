# Example: desktop

A desktop program is said by its window, its keys in order, the files it shares with other programs and the programs it opens.

A person keeps cards as text files. They search them in a window, open one with Enter, and see an edit made in another program at once.

## The book

`service.py`

```python
from ostler.words import *
from .entries.cards import Cards
from .entries.starts import Starts
from .entries.no_such_page import NoSuchPage

class DesktopService(Service):
    """A window that shows a file and saves what a person changes in it."""
    entries = (Cards, Starts, NoSuchPage)
    without = {"stop": "closing the window ends it and nothing runs behind",
               "settings": "it is the same on every machine",
               "logs": "a person has no place to read one"}
```

`entries/cards.py`

```python
class Cards(Screen):
    """The whole window. Enter opens the card that has the focus."""
    address = "cards"
    open_to = "everyone"
    says_nothing_on = (CardsRead, Opened)
    opens_as = Window(first="900 x 640", least="480 x 320", place="middle", title=Exact("Cards"), most="work area", closes="stops the app", remembers=("size", "place"), again="front")
    typed = Held(Search.words, starts="", until="app stops")
    asked = Held(bool, starts=False, until="page closes")
    cards = Loads(ReadAll, overlap="newest", with_={"words": typed})
    opening = Runs(OpenCard, overlap="first", with_={"key": Card.key})
    box = TextBox(typed, name="Search")
    row = Button(Text(Card.title), name=Card.title)
    help = Group(Heading("Keys"), Paragraph("Enter opens the card. Control+F searches. Escape goes back."), name="Keys")
    layout = Column(
        box,
        When(window.width >= 800, Text("Press ? for the keys")),
        When(cards.gives(NoFolder), Alert("The folder of cards cannot be read.")),
        When(opening.gives(NoEditor), Alert("No program opens this file.")),
        Each(Listed(Card, by="key up", text="bytes"), row, empty=Status("No card fits.")),
        When(asked, Over(help)))
    acts = (
        Act(page, "key", key="Escape", when=asked, does=Sets(asked, to=False)),
        Act(page, "key", key="Escape", when=~typed.empty, does=(Clears(typed), cards)),
        Act(page, "key", key="?", when=~box.focused, does=Sets(asked, to=True)),
        Act(page, "key", key="Control+F", does=Focus(box, select="all")),
        Act(box, "pause", after="0.3 seconds", does=cards),
        Act(row, "press", does=opening),
        Act(CardFiles, "changes", batch="0.2 seconds", does=cards))
```

`entries/starts.py`

```python
class Starts(Entry):
    """The person opens the app."""
    on = machine; address = "starts"
    gives = Goes(Cards)
```

`entries/no_such_page.py`

```python
class NoSuchPage(Screen):
    address = "anything else"
    open_to = "everyone"
    layout = Column(Heading("There is no such page."))
```

`core/open_card.py`

```python
class Opened(Result): pass

class NoEditor(Result): pass

class OpenCard(Core):
    results = (Opened, NoEditor)
    def run(self, key: Card.key):
        started = yield OpenInEditor(key=key)
        return NoEditor() if started.refused else Opened()
```

`core/read_all.py`

```python
import re

@rule((("# Milk\nTwo litres",), "Milk"), (("Milk",), ""), (("",), ""))
def title_of(text):
    """The words after the mark on the first line."""
    found = re.match(r"# (.*)", text)
    return found.group(1).strip() if found else ""

@rule((("", "Milk"), True), (("mi", "Milk"), True), (("zz", "Milk"), False), (("k mi", "Milk"), True))
def fits(words, title: Card.title):
    """Each word typed stands somewhere in the title, big and small letters alike."""
    return all(word in title.lower() for word in words.lower().split())

class CardsRead(Result): cards = [Card]

class NoFolder(Result): pass

class ReadAll(Core):
    results = (CardsRead, NoFolder)
    def run(self, words: Search.words):
        read = yield ReadCards()
        if read.refused:
            return NoFolder()
        found = [Card(key=one.key, title=title_of(one.text), text=one.text) for one in read.rows]
        return CardsRead(cards=[card for card in found if fits(words, card.title)])
```

`places/card_files.py`

```python
class CardFiles(Place):
    """One file per card. The person edits them with any editor too."""
    at = At(file, "~/cards/{key}.md")
    damaged = "left"; read_by = "the editor of the person"
    sample = "captures/card.md"
    text = Keeps(Card.text, "whole file")
```

`places/editor.py`

```python
class Editor(Place):
    at = At(machine, "the program set for .md files")
```

`places/open_in_editor.py`

```python
class OpenInEditor(Move):
    """The program the person set for this kind of file."""
    to = Editor; does = "open with"; within = "5 seconds"
    takes = {"key": Card.key, "file": Exact("~/cards/{key}.md")}
    answers = {"started": seen("2026-12-24", "captures/editor.png"), None: "refused"}
```

`places/read_cards.py`

```python
class ReadCards(Move):
    to = CardFiles; does = "read"; within = "5 seconds"
    rows = Listed(CardFiles, by="key up", text="bytes")
    gives = {"content": (Card.key, CardFiles.text)}
    answers = {"content": seen("2026-12-24", "captures/card.md"), "nothing": seen("2026-12-24", "captures/none.txt"), None: "refused"}
```

`values/card.py`

```python
class Card(Record):
    key = Field(str)
    title = Field(str, longest=200)
    text = Field(str)
```

`values/search.py`

```python
class Search(Record):
    """What the person looks for. It is kept nowhere."""
    words = Field(str, starts="")
```

## What to notice

- **`Window` gives the first size, the least size, the place and what closing does.** `remembers` lists what comes back next time.
- **One key can do two things, in order.** The first `Act` that fits wins. Escape first closes the help, then clears the search, then does nothing.
- **A key can depend on the focus.** `?` opens the help only when the search box does not have it.
- **Another program's edit is an event.** `CardFiles` changes, and the list is read again. `batch` makes many edits within a moment one read.
- **The title of a card is a rule** over the text of its file. A file with no such line has an empty title.
- **The part a person acts on has a name.** A screen reader and another program find it by that name.

## What each control leads to

The check works this out from the book:

```text
Cards
  opens
      runs ReadAll
        read CardFiles
  page · key Escape
      Sets asked to False
  page · key Escape
      Clears typed
      runs ReadAll
        read CardFiles
      then NoFolder: shows Alert
  page · key ?
      Sets asked to True
  page · key Control+F
      Focus box
  box · pause
      runs ReadAll
        read CardFiles
      then NoFolder: shows Alert
  row · press
      runs OpenCard
        open with Editor
      then NoEditor: shows Alert
  CardFiles · changes
      runs ReadAll
        read CardFiles
      then NoFolder: shows Alert

NoSuchPage
```
