from ostler.words import *
from ..values.note import Note
from ..places.read_row import ReadRow
from .no_note import NoNote
from .store_down import StoreDown

class Found(Result): note = Note

class ReadNote(Core):
    results = (Found, NoNote, StoreDown)
    def run(self, id: Note.id):
        read = yield ReadRow(id=id)
        if read.refused: return StoreDown()
        return NoNote() if read.answer == "nothing" else Found(note=read)
