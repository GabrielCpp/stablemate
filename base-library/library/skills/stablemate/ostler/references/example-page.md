# Example: page

A page with people's own files is said by its layout, the values it holds, its uploads and the parts it repeats.

A person sends a picture with a title, and a language model of another company writes its caption. Every part of the page and every control stands in the book.

## The book

`service.py`

```python
from ostler.words import *
from .shared.every_command import EveryCommand
from .shared.bar import Bar
from .entries.studio import Studio
from .entries.no_such_page import NoSuchPage
from .entries.add_by_command import AddByCommand
from .entries.other_words import OtherWords

class StudioService(Service):
    """Keeps pictures that a person sends, with a title written by a model."""
    entries = (Studio, NoSuchPage, AddByCommand, OtherWords)
    shared = (Bar, EveryCommand)
    without = {"start": "it prints nothing and does no work of its own",
               "stop": "a picture that is sent is cut off like any other",
               "logs": "it prints no line while it runs"}
```

`entries/studio.py`

```python
import re

@rule((("<b>Hi</b> <i>you</i>",), "Hi you"), (("plain",), "plain"))
def words_only(pasted):
    """What is pasted loses its marks."""
    return re.sub(r"<[^>]*>", "", pasted)

@rule(((1,), "100px"), ((8,), "800px"))
def shown_width(zoomed):
    """A picture is 100 pixels wide for each step of the slider."""
    return f"{zoomed * 100}px"

class Studio(Screen):
    address = "/"
    open_to = "everyone"
    says_nothing_on = (AllListed, Sent, PictureCame, NoPicture)
    head = Shows(page, title=Exact("Studio"), language=texts)
    opens_as = Window(first="960 x 720", least="480 x 400", title=Exact("Studio"), most="work area", closes="stops the app", remembers=("size", "place"), again="front")
    list = Loads(ListPictures, overlap="newest", again="returns")
    chosen = Held(Photo.content, starts=None, until="page closes")
    typed = Held(Photo.title, starts="", until="page closes")
    picked = Held(Photo.size, starts="small", until="page closes")
    ticked = Held(Photo.framed, starts=False, until="page closes")
    noted = Held(Photo.note, starts="", until="page closes")
    zoomed = Held(int, starts=1, until="page closes")
    send = Runs(SendPicture, overlap="first", with_={
        "content": From("held", name="chosen", of=Photo.content, wrong=TooLarge), "title": From("held", name="typed", of=Photo.title, wrong=BadTitle),
        "size": picked, "framed": ticked, "note": noted})
    picture = Loads(ShowPicture, with_={"id": Photo.id}, overlap="both, as answered", per=Photo.id)
    slow = Held(bool, starts=False, until="page closes")
    file = FileBox(chosen, name="Picture", kind="image/png, image/jpeg")
    title = TextBox(typed, name="Title", required=True)
    size = Pick(picked, name="Size", options=Photo.size)
    framed = Check(ticked, name="Framed")
    zoom = Slider(zoomed, name="Zoom", least=1, most=8, step=1)
    note = Editor(noted, name="Note", holds=("paragraph", "bold"), undo="one word", pasted=words_only)
    go = Button("Send", off=(chosen.empty | send.waiting))
    stop = Button("Stop waiting")
    rows = Table(Listed(Photo, by=("title up", "id up"), text="letters", ties="any"), name="Pictures",
                 columns={"Title": Text(Photo.title), "Size": Text(Photo.size), "Caption": Text(Photo.caption)})
    layout = Column(
        Paragraph("Send a picture and a caption is written for it."),
        Grid(file, title, size, framed, zoom, least="220px", gap="16px"),
        note,
        Row(go, Tip("A picture of 5 MB at most.", when=go.focused)),
        When(send.waiting, Row(Progress(name="Sending"), stop)),
        When(slow, Note("This takes longer than usual.")),
        When(send.gives(TooLarge), Alert("A picture of 5 MB at most.")),
        When(send.gives(BadTitle), Alert("A title has 1 to 80 letters.")),
        When(send.gives(NotSent), Alert("The picture was not sent. Try again.")),
        When(list.gives(ListDown), Alert("The pictures cannot be shown now.")),
        Pages(rows, most=20, by="numbers", empty=Status("No picture yet.")),
        Each(Listed(Photo, by="as given"), Group(
            Picture(Photo.content, name=Photo.title, width=shown_width),
            Player(Photo.clip, controls="shown", loads="length", inline=True))))
    waits = Act(clock, "every", every="8 seconds", when=send.waiting, does=Sets(slow, to=True))
    acts = (Act(go, "press", does=(Sets(slow, to=False), Restart(waits), send),
                on={Sent: (list, picture, Scroll(rows, to="top", smooth=True)), NotSent: Focus(go)}),
            Act(stop, "press", does=(Stop(send), Sets(slow, to=False))),
            waits)
```

`entries/no_such_page.py`

```python
class NoSuchPage(Screen):
    address = "anything else"
    open_to = "everyone"
    layout = Column(Heading("There is no such page."))
```

`entries/add_by_command.py`

```python
class AddByCommand(Entry):
    on = command; address = "studio add FILE"
    takes = {"title": From("argument", name="--title", of=Photo.title, wrong=BadTitle),
             "size": From("argument", name="--size", of=Photo.size, starts="small"),
             "framed": From("argument", name="--framed", of=Photo.framed, starts=False),
             "note": From("argument", name="--note", of=Photo.note, starts=""),
             "content": From("argument", name="FILE", of=Photo.content, wrong=TooLarge)}
    runs = SendPicture
    answers = {Sent: Shows(command, out=Exact("{id}"), exit=0),
               BadTitle: Shows(command, err=Exact("A title has 1 to 80 letters."), exit=2),
               TooLarge: Shows(command, err=Exact("A picture of 5 MB at most."), exit=2),
               NotSent: Shows(command, err=Exact("The picture was not sent. Try again."), exit=1)}
```

`entries/other_words.py`

```python
class OtherWords(Entry):
    """No word, another word, or an option not listed above."""
    on = command; address = "anything else"
    gives = Shows(command, err=Exact("usage: studio add FILE --title TITLE [--size SIZE] [--framed] [--note NOTE]"), exit=2)
```

`shared/bar.py`

```python
class Bar(Around):
    """The bar every page has."""
    entries = "all"; on = page
    frame = Column(Row(Icon("boat", name="Studio", width="24px"), Space(), Link("Pictures", goes=Goes("/"))), Inside())
```

`shared/every_command.py`

```python
class EveryCommand(Around):
    """How the options of each command are read."""
    entries = "all"; on = command
    again = "last"
    options = Options(unknown="anything else", equals="read")
```

`core/bad_title.py`

```python
class BadTitle(Result): pass
```

`core/list_pictures.py`

```python
class AllListed(Result): photos = [Photo]

class ListDown(Result): pass

class ListPictures(Core):
    results = (AllListed, ListDown)
    def run(self):
        read = yield ReadAll()
        return ListDown() if read.refused else AllListed(photos=read.rows)
```

`core/send_picture.py`

```python
class Sent(Result): id = Photo.id

class NotSent(Result): pass

class SendPicture(Core):
    """The person hears back once the file and the row are both kept. The caption comes later."""
    results = (Sent, NotSent)
    def run(self, title: Photo.title, size: Photo.size, framed: Photo.framed, note: Photo.note, content: Photo.content):
        id = yield Photo.id
        kept = yield Together(KeepFile(id=id, content=content), AddRow(id=id, title=title, size=size, framed=framed, note=note))
        if kept.refused:
            return NotSent()
        yield AfterAnswer(WriteCaption(id=id, content=content), within="2 minutes")
        return Sent(id=id)
```

`core/show_picture.py`

```python
class PictureCame(Result): content = Photo.content

class NoPicture(Result): pass

class ShowPicture(Core):
    results = (PictureCame, NoPicture)
    def run(self, id: Photo.id):
        read = yield ReadFile(id=id)
        return PictureCame(content=read.content) if read.answer == "one" else NoPicture()
```

`core/too_large.py`

```python
class TooLarge(Result): pass
```

`core/write_caption.py`

```python
@rule((("  A boat", ""), "A boat"), ((" on a lake", "A boat"), "A boat on a lake"))
def joined(piece, so_far: Photo.caption):
    """The first piece loses the spaces it starts with."""
    return so_far + piece if so_far else piece.lstrip()

class Written(Result): caption = Photo.caption

class NoCaption(Result): pass

class WriteCaption(Core):
    """Asks up to three times. Each gap is drawn anew, between one and three seconds."""
    results = (Written, NoCaption)
    def run(self, id: Photo.id, content: Photo.content):
        reply = yield Again(AskWriter(picture=content), times=3, after=Between(1, 3), on=("limited",))
        if reply.refused or reply.answer == "limited":
            return NoCaption()
        caption = yield Pieces(reply, through=joined, starts="", silence="10 seconds", within="60 seconds")
        saved = yield SaveCaption(id=id, caption=caption)
        return NoCaption() if saved.refused else Written(caption=caption)
```

`places/add_row.py`

```python
class AddRow(Move):
    to = Rows; does = "add"; within = "5 seconds"
    takes = {"id": Rows.id}
    changes = (Rows.id, Rows.title, Rows.size, Rows.framed, Rows.note)
    answers = {"added": ours, None: "refused"}
```

`places/ask_writer.py`

```python
class AskWriter(Move):
    """The caption comes in pieces of text."""
    to = Writer; does = "call"; within = "60 seconds"
    takes = {"picture": Photo.content}
    gives = {"text": Photo.caption}
    answers = {"text": seen("2026-12-24", "captures/writer-pieces.txt"),
               "limited": asked("How long does the writer ask us to wait?"), None: "refused"}
```

`places/files.py`

```python
class Files(Place):
    """The picture itself, one for each row."""
    at = At(store)
    id = Keeps(Photo.id, unique=True)
    content = Keeps(Photo.content)
```

`places/keep_file.py`

```python
class KeepFile(Move):
    to = Files; does = "add"; within = "5 seconds"
    takes = {"id": Files.id}
    changes = (Files.id, Files.content)
    answers = {"added": ours, None: "refused"}
```

`places/read_all.py`

```python
class ReadAll(Move):
    to = Rows; does = "read"; within = "5 seconds"
    rows = Listed(Photo, by="id down")
    gives = {"id": Rows.id, "title": Rows.title, "size": Rows.size, "framed": Rows.framed, "caption": Rows.caption, "note": Rows.note, "clip": Rows.clip}
    answers = {"rows": ours, None: "refused"}
```

`places/read_file.py`

```python
class ReadFile(Move):
    to = Files; does = "read"; within = "5 seconds"
    takes = {"id": Files.id}; rows = Files.id
    gives = {"content": Files.content}
    answers = {"one": ours, "nothing": ours, None: "refused"}
```

`places/rows.py`

```python
class Rows(Place):
    at = At(store)
    id = Keeps(Photo.id, unique=True)
    title = Keeps(Photo.title)
    size = Keeps(Photo.size)
    framed = Keeps(Photo.framed)
    caption = Keeps(Photo.caption)
    note = Keeps(Photo.note)
    clip = Keeps(Photo.clip)
```

`places/save_caption.py`

```python
class SaveCaption(Move):
    to = Rows; does = "change"; within = "5 seconds"
    takes = {"id": Rows.id}; rows = Rows.id; changes = Rows.caption
    answers = {"changed": ours, "nothing": assumed("a row can be removed meanwhile"), None: "refused"}
```

`places/writer.py`

```python
api_key = Setting(str, sources=("STUDIO_WRITER_KEY",), secret=True, missing=Exact("STUDIO_WRITER_KEY is not set."))

class Writer(Place):
    """The language model another company runs. It never writes the same caption twice."""
    at = At(library, "the writer's own client")
    signed_by = Signed(api_key, whose="the app", header="Authorization: Bearer {value}")
    sample = "captures/writer-pieces.txt"
    engine = Engine("acme-writer", version="2.1", score="captures/judge-captions.md", pass_="18 of 20")
```

`values/photo.py`

```python
class Photo(Record):
    """A picture somebody sent, and the caption an outside model wrote for it."""
    id = Field(str, drawn="uuid 7", unique=True)
    title = Field(str, least=1, longest=80)
    size = Field("small", "large", starts="small", other="small")
    framed = Field(bool, starts=False)
    content = Field(bytes, longest=5_000_000)
    caption = Field(str, longest=400, starts="")
    note = Field(str, starts="")
    clip = Field(str, optional=True)
```

`values/texts.py`

```python
texts = Texts(languages=("en", "fr"), chosen=("the account", "the browser"), missing="en")
```

`plays/send_a_boat.py`

```python
send_a_boat = World(first=((Studio.file, "choose", "a-boat.jpg"), (Studio.title, "type", "A boat"), (Studio.go, "press", None)))
```

`plays/writer_down.py`

```python
@rule(((1,), {"title": "Picture 1", "content": "a-boat.jpg"}), ((40,), {"title": "Picture 40", "content": "a-boat.jpg"}))
def nth_picture(n):
    return {"title": f"Picture {n}", "content": "a-boat.jpg"}

writer_down = World(fill={AddByCommand: (40, nth_picture)}, place={Writer: None}, machine="language fr")
```

## What to notice

- **`Bar` is shared by the pages.** `Inside()` marks the spot where each page stands.
- **A held value is not a stored one.** What the person types is `Held`. The record gets it only when `send` runs, through `with_`.
- **`layout` holds the whole page.** `When` says which parts stand there while a picture is being sent, after 8 seconds, and after a failure. `Pages` says what stands there with no picture.
- **The file and the row are kept together.** `yield Photo.id` draws the id once, and both moves use it.
- **The person does not wait for the caption.** `AfterAnswer` asks for it once the answer has left.
- **A model's words are never twice the same.** `Engine` names the model and its version. A judge scores new captions against a file of the book, and 18 of 20 must pass.
- **`asked` marks an open question.** Nobody has seen how long the model asks to wait. A builder reports it and does not guess.
- **`World` sets the scene of a play:** forty pictures, a model that is down, a machine in French.

## What each control leads to

The check works this out from the book, down to the file and the row:

```text
Studio
  opens
      runs ListPictures
        read Rows
  opens
      runs ShowPicture
        read Files
  go · press
      Sets slow to False
      Restart waits
      runs SendPicture
        add Files: changes id, content
          read back on Studio: when the save ends
        add Rows: changes id, title, size, framed, note
          read back on Studio: when the save ends
        call Writer
        change Rows: changes caption
          read back on Studio: when the save ends
      then NotSent: shows Alert
      then Sent: Loads ListPictures; Loads ShowPicture; Scroll rows to 'top'
      then NotSent: Focus go
  stop · press
      Stop send
      Sets slow to False
  clock · every
      Sets slow to True

NoSuchPage
```
