from ostler.words import *
from ..values.note import Note
from ..rules.trimmed import trimmed
from ..core.bad_title import BadTitle
from ..core.create_note import CreateNote, Created
from ..core.store_down import StoreDown
from ..shared.bad_title import bad_title
from ..shared.down import down
from .get_note import GetNote

class PostNote(Entry):
    on = call; address = "POST /notes"; open_to = "everyone"
    takes = {"title": From("body", of=Note.title, check=trimmed, wrong=BadTitle)}
    runs = CreateNote
    answers = {Created: Shows(call, status=201, header={"Location": Leads(GetNote, with_={"id": Created.note.id})}, body=Note), BadTitle: bad_title, StoreDown: down}
