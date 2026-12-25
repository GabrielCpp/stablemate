from ostler.words import *
from ..values.unit import Unit

class OnTurnStarts(Entry):
    """A mod's own function, which the game calls at the start of each turn. What it gives back is the new count of the unit."""
    on = host; address = "onTurnStarts(unit, left)"
    takes = {"unit": From("argument", of=Unit.id), "left": From("argument", of=Unit.left)}
    gives = Shows(host, changes=Unit.left)
