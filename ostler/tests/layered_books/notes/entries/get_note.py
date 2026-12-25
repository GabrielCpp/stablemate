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
