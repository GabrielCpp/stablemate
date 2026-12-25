from ostler.words import *
from ..values.match import Match

class Matches(Place):
    """Every match that runs. A server that stops loses them."""
    at = At(store, keeps="until the server stops")
    id = Keeps(Match.id, unique=True)
    turn = Keeps(Match.turn)
    seats = Keeps(Match.seats)
