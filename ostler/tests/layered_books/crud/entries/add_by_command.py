from ostler.words import *
from ..values.note import Note
from ..rules.trimmed import trimmed
from ..core.bad_title import BadTitle
from ..core.create_note import CreateNote, Created
from ..core.store_down import StoreDown

class AddByCommand(Entry):
    """The one way notes come into a new copy of the app without its callers."""
    on = command; address = "notes add TITLE"
    takes = {"title": From("argument", name="TITLE", of=Note.title, check=trimmed, wrong=BadTitle)}
    runs = CreateNote
    answers = {Created: Shows(command, out=Exact("{note.id}"), exit=0),
               BadTitle: Shows(command, err=Exact("title must be 1 to 80 characters"), exit=2),
               StoreDown: Shows(command, err=Exact("try again later"), exit=1)}
