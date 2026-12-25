from ostler.words import *
from ..values.note import Note
from .notes_table import NotesTable
from .row import row

class ReadRows(Move):
    to = NotesTable; does = "read"; within = "5 seconds"
    rows = Listed(Note, by="changed_at down", ties="id up", most=50)
    gives = {"rows": row}
    answers = {"rows": ours, None: "refused"}
