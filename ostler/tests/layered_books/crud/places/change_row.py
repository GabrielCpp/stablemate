from ostler.words import *
from ..values.note import Note
from .notes_table import NotesTable
from .row import row

class ChangeRow(Move):
    to = NotesTable; does = "change"; within = "5 seconds"
    takes = {"rows": {"id": Note.id}}
    changes = (NotesTable.title, NotesTable.changed_at); gives = {"rows": row}
    answers = {"changed": ours, "nothing": ours, None: "refused"}
