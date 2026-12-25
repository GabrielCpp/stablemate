from ostler.words import *
from ..values.note import Note
from ..core.delete_note import DeleteNote, Deleted
from ..core.no_note import NoNote
from ..core.store_down import StoreDown
from ..shared.down import down
from ..shared.no_note import no_note

class DeleteOne(Entry):
    on = call; address = "DELETE /notes/{id}"; open_to = "everyone"
    takes = {"id": From("path", of=Note.id)}
    runs = DeleteNote
    answers = {Deleted: Shows(call, status=204), NoNote: no_note, StoreDown: down}
