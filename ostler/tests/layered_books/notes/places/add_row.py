from ostler.words import *
from .notes_table import NotesTable
from .whole import whole

class AddRow(Move):
    to = NotesTable; does = "add"; within = "5 seconds"
    changes = whole; gives = {"rows": whole}
    answers = {"added": ours, None: "refused"}
