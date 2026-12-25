from ostler.words import *
from ..values.match import Match
from ..values.seat import Seat
from ..core.end_turn import EndTurn, NextTurn, NoMatch, Waiting

class Ready(Entry):
    on = line; address = "ready"
    open_to = "everyone"
    takes = {"id": From("message", of=Match.id, wrong=NoMatch), "player": From("message", of=Seat.player, wrong=NoMatch)}
    runs = EndTurn
    says_nothing_on = (Waiting, NextTurn)
    answers = {NoMatch: Shows(line, close=Exact("no such match"))}
