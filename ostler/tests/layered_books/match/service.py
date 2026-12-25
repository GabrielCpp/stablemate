from ostler.words import *
from .entries.ready import Ready

class MatchService(Service):
    """A plugin that a game loads, which plays one side."""
    entries = (Ready,)
    without = {"start": "the game that loads it starts it",
               "stop": "the game that loads it stops it",
               "settings": "it takes all it needs from the game",
               "logs": "the game shows no line of a plugin"}
