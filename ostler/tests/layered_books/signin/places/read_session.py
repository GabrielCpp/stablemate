from ostler.words import *
from ..values.session import Session
from .sessions import Sessions

class ReadSession(Move):
    to = Sessions; does = "read"; within = "5 seconds"
    takes = {"id": Session.id}; rows = Sessions.id
    gives = {"person": Sessions.person}
    answers = {"one": ours, "nothing": ours, None: "refused"}
