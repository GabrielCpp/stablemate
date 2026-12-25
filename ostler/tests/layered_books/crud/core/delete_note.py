from ostler.words import *
from ..values.note import Note
from ..places.delete_row import DeleteRow
from .no_note import NoNote
from .store_down import StoreDown

class Deleted(Result): pass

class DeleteNote(Core):
    results = (Deleted, NoNote, StoreDown)
    def run(self, id: Note.id):
        done = yield DeleteRow(id=id)
        if done.refused: return StoreDown()
        return NoNote() if done.answer == "nothing" else Deleted()
