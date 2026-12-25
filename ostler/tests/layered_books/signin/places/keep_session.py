from ostler.words import *
from .sessions import Sessions

class KeepSession(Move):
    to = Sessions; does = "add"; within = "5 seconds"
    changes = (Sessions.id, Sessions.person)
    answers = {"added": ours, None: "refused"}
