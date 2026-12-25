from ostler.words import *
from ..values.note import Note
from ..values.person import Person
from ..places.archive_flag import ArchiveFlag
from ..places.archive_row import ArchiveRow
from ..places.erase_row import EraseRow
from .no_note import NoNote
from .store_down import StoreDown

class Archived(Result): pass

class Erased(Result): pass

class RemoveNote(Core):
    """Archives the note when the flag is on, and erases it when it is off."""
    results = (Archived, Erased, NoNote, StoreDown)
    def run(self, id: Note.id, person: Person.id):
        flag = yield ArchiveFlag(person=person)
        if flag.answer == "on":
            done = yield ArchiveRow(id=id, owner=person, archived=True)
        else:
            done = yield EraseRow(id=id, owner=person)
        if done.refused:
            return StoreDown()
        if done.answer == "nothing":
            return NoNote()
        return Archived() if flag.answer == "on" else Erased()
