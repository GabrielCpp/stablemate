# Folder

A book is a folder with one item in each file, and one file that lists every way in.

A writer who changes one call opens one small file. A reviewer sees one file per change, and two writers do not meet in the same file. A book of a large app holds thousands of items, and one file with all of them could not be read or merged. This page shows the whole folder of one book, says where each kind of item goes, and gives the rules the check holds.

## One whole folder

Notes are read, added and removed over the web, behind a sign-in at another company. This is every file of that book. The [sharing](sharing.md) page explains what several of them say.

| File | What it holds |
|---|---|
| `service.py` | `NotesService`, the list of every entry |
| `entries/get_note.py` | `GetNote`, what goes in on `call`, at `GET /notes/{id}` |
| `entries/post_note.py` | `PostNote`, what goes in on `call`, at `POST /notes` |
| `entries/delete_note.py` | `DeleteNote`, what goes in on `call`, at `DELETE /notes/{id}` |
| `entries/anything_else.py` | `AnythingElse`, what goes in on `call`, at `anything else` |
| `entries/add_by_command.py` | `AddByCommand`, what goes in on `command`, at `notes add PERSON TITLE` |
| `entries/other_words.py` | `OtherWords`, what goes in on `command`, at `anything else` |
| `shared/by_id.py` | `by_id`, a value that files share |
| `shared/every_call.py` | `EveryCall`, what many entries share |
| `shared/no_note.py` | `no_note`, a value that files share |
| `core/bad_title.py` | `BadTitle`, an end that several cores have |
| `core/check_sign_in.py` | `CheckSignIn`, a decision that ends in `SignedIn`, `NotSignedIn`, `SignInDown` |
| `core/create_note.py` | `CreateNote`, a decision that ends in `Created`, `StoreDown` |
| `core/no_note.py` | `NoNote`, an end that several cores have |
| `core/read_note.py` | `ReadNote`, a decision that ends in `Found`, `NoNote`, `StoreDown` |
| `core/remove_note.py` | `RemoveNote`, a decision that ends in `Archived`, `Erased`, `NoNote`, `StoreDown` |
| `core/store_down.py` | `StoreDown`, an end that several cores have |
| `rules/says.py` | `says`, the words of an answer, built from one text |
| `rules/trimmed.py` | `trimmed`, a rule |
| `places/add_row.py` | `AddRow`, a move: `add` on `NotesTable` |
| `places/archive_flag.py` | `ArchiveFlag`, a move: `call` on `Flags` |
| `places/archive_row.py` | `ArchiveRow`, a move: `change` on `NotesTable` |
| `places/ask_who.py` | `AskWho`, a move: `send` on `Auth0` |
| `places/auth0.py` | `Auth0`, a place, on `call` |
| `places/erase_row.py` | `EraseRow`, a move: `delete` on `NotesTable` |
| `places/flags.py` | `Flags`, a place, on `library` |
| `places/mine.py` | `mine`, a value that files share |
| `places/notes_table.py` | `NotesTable`, a place, on `store` |
| `places/read_row.py` | `ReadRow`, a move: `read` on `NotesTable` |
| `places/whole.py` | `whole`, a value that files share |
| `values/note.py` | `Note`, a record |
| `values/person.py` | `Person`, a record |
| `values/session.py` | `Session`, a record |

`service.py` is the page to open first. Its sentence says what the service does, and it imports each entry:

`service.py`

```python
from ostler.words import *
from .shared.every_call import EveryCall
from .entries.get_note import GetNote
from .entries.post_note import PostNote
from .entries.delete_note import DeleteNote
from .entries.anything_else import AnythingElse
from .entries.add_by_command import AddByCommand
from .entries.other_words import OtherWords

class NotesService(Service):
    """Keeps each person's notes behind a sign-in of another company, with one feature that is on for some."""
    entries = (GetNote, PostNote, DeleteNote, AnythingElse, AddByCommand, OtherWords)
    shared = (EveryCall,)
    without = {"start": "it prints nothing and does no work of its own",
               "stop": "a call that runs is cut off like any other",
               "logs": "it prints no line while it runs"}
```

An entry is then one file. Its imports name each thing it rests on, so an editor jumps from the call to its decision, and from there to the store:

`entries/get_note.py`

```python
from ostler.words import *
from ..values.note import Note
from ..core.no_note import NoNote
from ..core.read_note import Found, ReadNote
from ..shared.by_id import by_id
from ..shared.no_note import no_note

class GetNote(Entry):
    on = call; address = "GET /notes/{id}"
    takes = by_id
    runs = ReadNote
    answers = {Found: Shows(call, status=200, body=Note), NoNote: no_note}
```

`core/read_note.py`

```python
from ostler.words import *
from ..values.note import Note
from ..values.person import Person
from ..places.read_row import ReadRow
from .no_note import NoNote
from .store_down import StoreDown

class Found(Result): note = Note

class ReadNote(Core):
    results = (Found, NoNote, StoreDown)
    def run(self, id: Note.id, person: Person.id):
        read = yield ReadRow(id=id, owner=person)
        if read.refused:
            return StoreDown()
        return NoNote() if read.answer == "nothing" else Found(note=read)
```

`places/read_row.py`

```python
from ostler.words import *
from .mine import mine
from .notes_table import NotesTable
from .whole import whole

class ReadRow(Move):
    to = NotesTable; does = "read"; within = "5 seconds"
    takes = {"rows": mine}; gives = {"rows": whole}
    answers = {"one": ours, "nothing": ours, None: "refused"}
```

## Where an item goes

The folder says which layer an item belongs to. [Three layers](three-layers.md) says what each layer holds.

| Folder | Layer | One file holds |
|---|---|---|
| `entries/` | what goes in | one screen, call, command, message, packet or clock job |
| `shared/` | what goes in | one `Around`, or one answer or held value that several entries use |
| `core/` | what is decided | one core with the ends that are only its own, or one end that several cores have |
| `rules/` | what is decided | one rule that several files use |
| `places/` | what comes out | one place, or one move |
| `values/` | under all three | one record, setting or set of texts |
| `plays/` | proof | one `World`, the state a play starts from |

These stand beside the Python, and no Python is in them:

| Name | What it holds |
|---|---|
| `captures/` | the samples that `seen` and `sample` name |
| `look/` | the look, one folder per screen. [`ostler book look`](commands.md#what-look-keeps) writes it |
| `decisions/` | why something is so, one decision per file |
| `SOURCES` | which code of the app each file was read from |

## The rules of the folder

The check refuses a book that breaks one of these, and says which file to move where.

1. **One item per file.** An entry, a core, a place, a move, a record, an `Around` and a `World` each have their own file.
2. **The file carries the name of its item.** `ReadNote` stands in `read_note.py`.
3. **A small thing stays with its only user.** An end stays with its one core. A rule or a setting that one file uses stays in that file. When a second file needs it, it moves to a file of its own.
4. **`service.py` holds one `Service` and nothing else.** `entries` lists every entry, and `shared` lists every `Around`. An entry that is not listed is refused, so nobody loses one.
5. **A file imports down, never up.** An entry knows cores, places, rules and values. A core knows places, rules and values. A place knows rules and values. A value knows rules.
6. **Two pages that lead to each other use the address.** `Goes("/history")` names a page without importing it, and the check refuses an address no entry has.
7. **A name stands once in the whole book.** A search for it finds one item.
8. **Every file is used.** The check refuses a file that nothing reaches from `service.py` or from `plays/`.
9. **A file has at most 400 lines.** A person reads one item in one sitting. A longer page gives each of its parts, such as a dialog, a file in `shared/PAGE/`. The file is named after the part's box. The values the part holds, its buttons and the list of its acts stay in that file, and the page takes them from there. This holds while one page uses the part. A longer core gives each of its steps one in `core/`. `service.py` alone grows with the entries it lists.

## When a folder grows

A folder with more than about twenty files gets a folder per feature inside it. The feature has the same name in each layer, such as `entries/orders/`, `core/orders/` and `places/orders/`. The layer stays the outer folder, because the imports follow the layers. An item that several features use stays at the top of its layer.

## What ties a file to the code

The writer of a book reads an app that exists. `SOURCES` has one line for each file of the book and each piece of code it says:

```text
core/read_note.py        api/notes.go::Read         5c1e09aa
entries/get_note.py      api/routes.go::getNote     91f2d47b
```

The last part is a fingerprint of that code. When the code changes, the fingerprint no longer fits, and the check lists the file to read again. It also lists each source file of the app that no line names or reaches. The writer adds the first two parts, and `ostler book stamp` adds the third. The Python never names the code, because someone who rebuilds the app has other code and the same book.
