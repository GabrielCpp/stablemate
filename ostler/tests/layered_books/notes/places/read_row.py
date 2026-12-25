from ostler.words import *
from .mine import mine
from .notes_table import NotesTable
from .whole import whole

class ReadRow(Move):
    to = NotesTable; does = "read"; within = "5 seconds"
    takes = {"rows": mine}; gives = {"rows": whole}
    answers = {"one": ours, "nothing": ours, None: "refused"}
