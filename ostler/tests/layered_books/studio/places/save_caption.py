from ostler.words import *
from .rows import Rows

class SaveCaption(Move):
    to = Rows; does = "change"; within = "5 seconds"
    takes = {"id": Rows.id}; rows = Rows.id; changes = Rows.caption
    answers = {"changed": ours, "nothing": assumed("a row can be removed meanwhile"), None: "refused"}
