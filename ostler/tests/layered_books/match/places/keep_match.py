from ostler.words import *
from ..values.match import Match
from .matches import Matches

class KeepMatch(Move):
    to = Matches; does = "change"; within = "1 second"
    takes = {"id": Match.id}; rows = Matches.id
    changes = (Matches.seats, Matches.turn)
    answers = {"changed": ours, "nothing": ours, None: "refused"}
