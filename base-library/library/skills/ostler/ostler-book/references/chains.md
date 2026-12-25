# Chains

A chain is a value that one entry gives and another entry takes, and the check works out every chain from the fields alone.

A caller creates a note, and wants to read that same note back. A page of addresses does not say that the `id` in one answer belongs in the address of another call. A builder would have to guess it. In a book both places name the field `Note.id`, so the link is stated and a play can walk it.

## The whole book of a list of notes

`service.py`

```python
from ostler.words import *
from .shared.every_call import EveryCall
from .entries.get_note import GetNote
from .entries.get_notes import GetNotes
from .entries.put_note import PutNote
from .entries.delete_one import DeleteOne
from .entries.post_note import PostNote
from .entries.anything_else import AnythingElse
from .entries.add_by_command import AddByCommand
from .entries.other_words import OtherWords

class CrudService(Service):
    """Keeps a list of notes that a program reads and changes over the web."""
    entries = (GetNote, GetNotes, PutNote, DeleteOne, PostNote, AnythingElse, AddByCommand, OtherWords)
    shared = (EveryCall,)
    without = {"start": "it prints nothing and needs nothing to start",
               "stop": "a call that runs is cut off like any other",
               "settings": "it is the same everywhere it runs",
               "logs": "it prints no line while it runs"}
```

`entries/get_note.py`

```python
class GetNote(Entry):
    on = call; address = "GET /notes/{id}"; open_to = "everyone"
    takes = {"id": From("path", of=Note.id)}
    runs = ReadNote
    answers = {Found: Shows(call, status=200, body=Note), NoNote: no_note, StoreDown: down}
```

`entries/get_notes.py`

```python
class GetNotes(Entry):
    on = call; address = "GET /notes"; open_to = "everyone"
    runs = ListNotes
    answers = {Page: Shows(call, status=200, body={"notes": [Note]}), StoreDown: down}
```

`entries/put_note.py`

```python
class PutNote(Entry):
    on = call; address = "PUT /notes/{id}"; open_to = "everyone"
    takes = {"id": From("path", of=Note.id), "title": From("body", of=Note.title, check=trimmed, wrong=BadTitle)}
    runs = ChangeNote
    answers = {Changed: Shows(call, status=200, body=Note), BadTitle: bad_title, NoNote: no_note, StoreDown: down}
```

`entries/delete_one.py`

```python
class DeleteOne(Entry):
    on = call; address = "DELETE /notes/{id}"; open_to = "everyone"
    takes = {"id": From("path", of=Note.id)}
    runs = DeleteNote
    answers = {Deleted: Shows(call, status=204), NoNote: no_note, StoreDown: down}
```

`entries/post_note.py`

```python
class PostNote(Entry):
    on = call; address = "POST /notes"; open_to = "everyone"
    takes = {"title": From("body", of=Note.title, check=trimmed, wrong=BadTitle)}
    runs = CreateNote
    answers = {Created: Shows(call, status=201, header={"Location": Leads(GetNote, with_={"id": Created.note.id})}, body=Note), BadTitle: bad_title, StoreDown: down}
```

`entries/anything_else.py`

```python
class AnythingElse(Entry):
    """Any method and path that no entry above has."""
    on = call; address = "anything else"; open_to = "everyone"
    gives = Shows(call, status=404, body=says("no such address"))
```

`entries/add_by_command.py`

```python
class AddByCommand(Entry):
    """The one way notes come into a new copy of the app without its callers."""
    on = command; address = "notes add TITLE"
    takes = {"title": From("argument", name="TITLE", of=Note.title, check=trimmed, wrong=BadTitle)}
    runs = CreateNote
    answers = {Created: Shows(command, out=Exact("{note.id}"), exit=0),
               BadTitle: Shows(command, err=Exact("title must be 1 to 80 characters"), exit=2),
               StoreDown: Shows(command, err=Exact("try again later"), exit=1)}
```

`entries/other_words.py`

```python
class OtherWords(Entry):
    """No word, another word, or an option not listed above."""
    on = command; address = "anything else"
    gives = Shows(command, err=Exact("usage: notes add TITLE"), exit=2)
```

`shared/bad_title.py`

```python
bad_title = Shows(call, status=400, body=says("title must be 1 to 80 characters"))
```

`shared/down.py`

```python
down = Shows(call, status=503, body=says("try again later"))
```

`shared/no_note.py`

```python
no_note = Shows(call, status=404, body=says("no such note"))
```

`core/bad_body.py`

```python
class BadBody(Result): pass
```

`core/too_much.py`

```python
class TooMuch(Result): pass
```

`shared/every_call.py`

```python
class EveryCall(Around):
    """How each call is read, and what each answer has."""
    entries = "all"; on = call
    under = ""
    body = Body(missing=BadBody, unreadable=BadBody, after=BadBody, capitals="other", longest=100_000, too_large=TooMuch)
    other_method = "anything else"
    origins = "not looked at"
    adds = Shows(call, header={"Content-Type": Exact("application/json")})
    answers = {BadBody: Shows(call, status=400, body=says("send one JSON object")),
               TooMuch: Shows(call, status=413, body=says("send 100 kB at most"))}
```

`core/bad_title.py`

```python
class BadTitle(Result): pass
```

`core/change_note.py`

```python
class Changed(Result): note = Note

class ChangeNote(Core):
    results = (Changed, NoNote, StoreDown)
    def run(self, id: Note.id, title: Note.title):
        done = yield ChangeRow(id=id, title=title)
        if done.refused: return StoreDown()
        return NoNote() if done.answer == "nothing" else Changed(note=done)
```

`core/create_note.py`

```python
class Created(Result): note = Note

class CreateNote(Core):
    results = (Created, StoreDown)
    def run(self, title: Note.title):
        added = yield AddRow(title=title)
        return StoreDown() if added.refused else Created(note=added)
```

`core/delete_note.py`

```python
class Deleted(Result): pass

class DeleteNote(Core):
    results = (Deleted, NoNote, StoreDown)
    def run(self, id: Note.id):
        done = yield DeleteRow(id=id)
        if done.refused: return StoreDown()
        return NoNote() if done.answer == "nothing" else Deleted()
```

`core/list_notes.py`

```python
class Page(Result): notes = Field([Note])

class ListNotes(Core):
    results = (Page, StoreDown)
    def run(self):
        read = yield ReadRows()
        return StoreDown() if read.refused else Page(notes=read.rows)
```

`core/no_note.py`

```python
class NoNote(Result): pass
```

`core/read_note.py`

```python
class Found(Result): note = Note

class ReadNote(Core):
    results = (Found, NoNote, StoreDown)
    def run(self, id: Note.id):
        read = yield ReadRow(id=id)
        if read.refused: return StoreDown()
        return NoNote() if read.answer == "nothing" else Found(note=read)
```

`core/store_down.py`

```python
class StoreDown(Result): pass
```

`rules/says.py`

```python
def says(text): return {"error": Exact(text)}
```

`rules/trimmed.py`

```python
@rule((("  Milk ",), "Milk"), (("  ",), ""))
def trimmed(typed):
    """The text with the spaces around it gone."""
    return typed.strip()
```

`places/add_row.py`

```python
class AddRow(Move):
    to = NotesTable; does = "add"; within = "5 seconds"
    changes = row; gives = {"rows": row}
    answers = {"added": ours, None: "refused"}
```

`places/change_row.py`

```python
class ChangeRow(Move):
    to = NotesTable; does = "change"; within = "5 seconds"
    takes = {"rows": {"id": Note.id}}
    changes = (NotesTable.title, NotesTable.changed_at); gives = {"rows": row}
    answers = {"changed": ours, "nothing": ours, None: "refused"}
```

`places/delete_row.py`

```python
class DeleteRow(Move):
    to = NotesTable; does = "delete"; within = "5 seconds"
    takes = {"rows": {"id": Note.id}}
    changes = row
    answers = {"deleted": ours, "nothing": ours, None: "refused"}
```

`places/notes_table.py`

```python
class NotesTable(Place):
    at = At(store)
    id = Keeps(Note.id, unique=True)
    title = Keeps(Note.title)
    changed_at = Keeps(Note.changed_at)
```

`places/read_row.py`

```python
class ReadRow(Move):
    to = NotesTable; does = "read"; within = "5 seconds"
    takes = {"rows": {"id": Note.id}}
    gives = {"rows": row}
    answers = {"one": ours, "nothing": ours, None: "refused"}
```

`places/read_rows.py`

```python
class ReadRows(Move):
    to = NotesTable; does = "read"; within = "5 seconds"
    rows = Listed(Note, by="changed_at down", ties="id up", most=50)
    gives = {"rows": row}
    answers = {"rows": ours, None: "refused"}
```

`places/row.py`

```python
row = (NotesTable.id, NotesTable.title, NotesTable.changed_at)
```

`values/note.py`

```python
class Note(Record):
    id = Field(str, drawn="uuid 4")
    title = Field(str, least=1, longest=80)
    changed_at = Field(str, drawn="clock", shape="2026-12-24T09:30:00.123Z")
```

## How a chain is deduced

1. `PostNote` ends in `Created`, which holds a whole `Note`. The answer shows it, so the caller now holds a `Note.id`.
2. `GetNote` takes `{id}` from its path, and says `of=Note.id`. Only a value of the field `Note.id` fits there.
3. `AddRow` writes `NotesTable.id`, which keeps `Note.id`. `ReadRow` looks for a row by that same field. So the row it finds is the one that was added.
4. The title was written as sent, and the read gives that column. So the caller sees the title they sent.

A caller never meets a chain that these steps do not allow. An `id` of another record is another field, and the check refuses to hand it over. When an entry takes a field that nothing gives, the check says so.

## The chains of this book

`ostler book explain MODULE NAME` prints the chains an entry stands in. A line reads: do the first call, hand its value to the second, and expect this end.

```text
POST /notes  ->  GET /notes/{id}
    by Note.id from Created: Found, Note.title as sent
POST /notes  ->  GET /notes
    Page, Note.title as sent
POST /notes  ->  PUT /notes/{id}
    by Note.id from Created: Changed; then GET /notes/{id} gives Found, Note.title as sent
POST /notes  ->  DELETE /notes/{id}
    by Note.id from Created: Deleted; then GET /notes/{id} gives NoNote
POST /notes  ->  notes add TITLE
    Created; then GET /notes/{id} gives Found
notes add TITLE  ->  GET /notes/{id}
    by Note.id from Created: Found, Note.title as sent
notes add TITLE  ->  GET /notes
    Page, Note.title as sent
notes add TITLE  ->  PUT /notes/{id}
    by Note.id from Created: Changed; then GET /notes/{id} gives Found, Note.title as sent
notes add TITLE  ->  DELETE /notes/{id}
    by Note.id from Created: Deleted; then GET /notes/{id} gives NoNote
notes add TITLE  ->  POST /notes
    Created; then GET /notes/{id} gives Found
```

## The link inside an answer

`Leads(GetNote, with_={"id": Created.note.id})` puts the address of the new note in the answer. The check fills each blank from the field named, and refuses a blank that nothing fills. A page uses `Goes(TicketPage, with_=...)` in the same way.
