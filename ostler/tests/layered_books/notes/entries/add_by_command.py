from ostler.words import *
from ..values.note import Note
from ..values.person import Person
from ..rules.trimmed import trimmed
from ..core.bad_title import BadTitle
from ..core.create_note import CreateNote, Created
from ..core.store_down import StoreDown

class AddByCommand(Entry):
    """Adds a note for the person it names. Whoever runs a command on the server is trusted."""
    on = command; address = "notes add PERSON TITLE"
    takes = {"person": From("argument", name="PERSON", of=Person.id, wrong=BadTitle),
             "title": From("argument", name="TITLE", of=Note.title, check=trimmed, wrong=BadTitle)}
    runs = CreateNote
    answers = {Created: Shows(command, out=Exact("{note.id}"), exit=0),
               BadTitle: Shows(command, err=Exact("title must be 1 to 80 characters"), exit=2),
               StoreDown: Shows(command, err=Exact("try again later"), exit=1)}
