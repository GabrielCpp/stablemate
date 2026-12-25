from ostler.words import *
from ..values.note import Note
from ..values.person import Person
from ..places.add_row import AddRow
from .store_down import StoreDown

class Created(Result): note = Note

class CreateNote(Core):
    results = (Created, StoreDown)
    def run(self, title: Note.title, person: Person.id):
        added = yield AddRow(title=title, owner=person)
        return StoreDown() if added.refused else Created(note=added)
