from ostler.words import *
from .notes_table import NotesTable
from .row import row

class AddRow(Move):
    to = NotesTable; does = "add"; within = "5 seconds"
    changes = row; gives = {"rows": row}
    answers = {"added": ours, None: "refused"}
