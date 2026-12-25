from ostler.words import *
from ..values.note import Note
from .notes_table import NotesTable
from .row import row

class DeleteRow(Move):
    to = NotesTable; does = "delete"; within = "5 seconds"
    takes = {"rows": {"id": Note.id}}
    changes = row
    answers = {"deleted": ours, "nothing": ours, None: "refused"}
