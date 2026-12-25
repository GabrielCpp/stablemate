from ostler.words import *
from ..values.match import Match
from .matches import Matches

class ReadMatch(Move):
    to = Matches; does = "read"; within = "1 second"
    takes = {"id": Match.id}; rows = Matches.id
    gives = {"rows": (Matches.id, Matches.turn, Matches.seats)}
    answers = {"one": ours, "nothing": ours, None: "refused"}
