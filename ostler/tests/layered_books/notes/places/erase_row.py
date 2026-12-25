from ostler.words import *
from .mine import mine
from .notes_table import NotesTable
from .whole import whole

class EraseRow(Move):
    to = NotesTable; does = "delete"; within = "5 seconds"
    takes = {"rows": mine}; changes = whole
    answers = {"deleted": ours, "nothing": ours, None: "refused"}
