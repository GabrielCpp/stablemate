from ostler.words import *
from .battle_screen import BattleScreen

class Starts(Entry):
    """The person starts the game."""
    on = machine; address = "starts"
    gives = Goes(BattleScreen)
