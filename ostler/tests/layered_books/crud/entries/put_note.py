from ostler.words import *
from ..values.note import Note
from ..rules.trimmed import trimmed
from ..core.bad_title import BadTitle
from ..core.change_note import ChangeNote, Changed
from ..core.no_note import NoNote
from ..core.store_down import StoreDown
from ..shared.bad_title import bad_title
from ..shared.down import down
from ..shared.no_note import no_note

class PutNote(Entry):
    on = call; address = "PUT /notes/{id}"; open_to = "everyone"
    takes = {"id": From("path", of=Note.id), "title": From("body", of=Note.title, check=trimmed, wrong=BadTitle)}
    runs = ChangeNote
    answers = {Changed: Shows(call, status=200, body=Note), BadTitle: bad_title, NoNote: no_note, StoreDown: down}
