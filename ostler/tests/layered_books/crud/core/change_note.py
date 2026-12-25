from ostler.words import *
from ..values.note import Note
from ..places.change_row import ChangeRow
from .no_note import NoNote
from .store_down import StoreDown

class Changed(Result): note = Note

class ChangeNote(Core):
    results = (Changed, NoNote, StoreDown)
    def run(self, id: Note.id, title: Note.title):
        done = yield ChangeRow(id=id, title=title)
        if done.refused: return StoreDown()
        return NoNote() if done.answer == "nothing" else Changed(note=done)
