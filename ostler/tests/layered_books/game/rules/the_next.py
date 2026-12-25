from ostler.words import *
from ..values.battle import Battle

@rule(((((2, 0, 0, 0, 9), (1, 1, 5, 5, 4)), 1), 1), ((((2, 0, 0, 0, 9), (1, 1, 5, 5, 4)), 2), 2), ((((2, 0, 0, 0, 0), (1, 1, 5, 5, 4)), 2), 1), (((), 1), None))
def the_next(units: Battle.units, turn):
    """The living units by id, each in its turn. Gives none when no unit lives."""
    alive = sorted(u.id for u in units if u.left > 0)
    return alive[(turn - 1) % len(alive)] if alive else None
