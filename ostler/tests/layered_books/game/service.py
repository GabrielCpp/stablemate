from ostler.words import *
from .entries.battle_screen import BattleScreen
from .entries.starts import Starts
from .entries.on_turn_starts import OnTurnStarts

class GameService(Service):
    """A match between players who move at the same time."""
    entries = (BattleScreen, Starts, OnTurnStarts)
    without = {"stop": "closing the window ends it and nothing runs behind",
               "logs": "a player has no place to read one"}
