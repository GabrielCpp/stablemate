from ostler.words import *
from ..values.note import Note

class NotesTable(Place):
    at = At(store)
    id = Keeps(Note.id, unique=True)
    owner = Keeps(Note.owner)
    title = Keeps(Note.title)
    archived = Keeps(Note.archived)
