from ostler.words import *
from ..values.note import Note

class NotesTable(Place):
    at = At(store)
    id = Keeps(Note.id, unique=True)
    title = Keeps(Note.title)
    changed_at = Keeps(Note.changed_at)
