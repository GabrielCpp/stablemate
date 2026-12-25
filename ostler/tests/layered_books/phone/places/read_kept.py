from ostler.words import *
from .on_phone import OnPhone

class ReadKept(Move):
    to = OnPhone; does = "read"; within = "1 second"
    takes = {"id": OnPhone.id}; rows = OnPhone.id
    gives = {"content": (OnPhone.title, OnPhone.done)}
    answers = {"one": ours, "nothing": ours, None: "refused"}
