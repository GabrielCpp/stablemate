from ostler.words import *
from ..values.note import Note
from ..core.no_note import NoNote
from ..core.read_note import Found, ReadNote
from ..core.store_down import StoreDown
from ..shared.down import down
from ..shared.no_note import no_note

class GetNote(Entry):
    on = call; address = "GET /notes/{id}"; open_to = "everyone"
    takes = {"id": From("path", of=Note.id)}
    runs = ReadNote
    answers = {Found: Shows(call, status=200, body=Note), NoNote: no_note, StoreDown: down}
