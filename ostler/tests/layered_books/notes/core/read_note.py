from ostler.words import *
from ..values.note import Note
from ..values.person import Person
from ..places.read_row import ReadRow
from .no_note import NoNote
from .store_down import StoreDown

class Found(Result): note = Note

class ReadNote(Core):
    results = (Found, NoNote, StoreDown)
    def run(self, id: Note.id, person: Person.id):
        read = yield ReadRow(id=id, owner=person)
        if read.refused:
            return StoreDown()
        return NoNote() if read.answer == "nothing" else Found(note=read)
