from ostler.words import *
from .on_phone import OnPhone

class KeepTask(Move):
    to = OnPhone; does = "add or change"; within = "1 second"
    takes = {"id": OnPhone.id}
    changes = (OnPhone.id, OnPhone.title, OnPhone.done)
    answers = {"changed": ours, None: "refused"}
