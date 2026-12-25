from ostler.words import *
from .mine import mine
from .notes_table import NotesTable

class ArchiveRow(Move):
    to = NotesTable; does = "change"; within = "5 seconds"
    takes = {"rows": mine}; changes = NotesTable.archived
    answers = {"changed": ours, "nothing": ours, None: "refused"}
