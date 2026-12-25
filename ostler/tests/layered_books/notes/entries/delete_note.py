from ostler.words import *
from ..core.no_note import NoNote
from ..core.remove_note import Archived, Erased, RemoveNote
from ..shared.by_id import by_id
from ..shared.no_note import no_note

class DeleteNote(Entry):
    on = call; address = "DELETE /notes/{id}"
    takes = by_id
    runs = RemoveNote
    answers = {Archived: Shows(call, status=200, body={"archived": True}),
               Erased: Shows(call, status=204),
               NoNote: no_note}
