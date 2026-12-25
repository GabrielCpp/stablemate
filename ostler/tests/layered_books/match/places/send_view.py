from ostler.words import *
from ..values.match import Match
from ..values.seat import Seat
from .players import Players

class SendView(Move):
    to = Players; does = "send"; within = "1 second"
    takes = {"to": Seat.player, "message": {"turn": Match.turn, "seats": Match.seats}}
    answers = {"sent": seen("2026-12-24", "captures/view.json"), None: "refused"}
