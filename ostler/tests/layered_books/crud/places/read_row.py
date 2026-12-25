from ostler.words import *
from ..values.note import Note
from .notes_table import NotesTable
from .row import row

class ReadRow(Move):
    to = NotesTable; does = "read"; within = "5 seconds"
    takes = {"rows": {"id": Note.id}}
    gives = {"rows": row}
    answers = {"one": ours, "nothing": ours, None: "refused"}
