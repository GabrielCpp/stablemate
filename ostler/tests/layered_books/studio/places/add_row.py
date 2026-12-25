from ostler.words import *
from .rows import Rows

class AddRow(Move):
    to = Rows; does = "add"; within = "5 seconds"
    takes = {"id": Rows.id}
    changes = (Rows.id, Rows.title, Rows.size, Rows.framed, Rows.note)
    answers = {"added": ours, None: "refused"}
