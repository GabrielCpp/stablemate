from ostler.words import *
from ..values.note import Note
from ..places.add_row import AddRow
from .store_down import StoreDown

class Created(Result): note = Note

class CreateNote(Core):
    results = (Created, StoreDown)
    def run(self, title: Note.title):
        added = yield AddRow(title=title)
        return StoreDown() if added.refused else Created(note=added)
