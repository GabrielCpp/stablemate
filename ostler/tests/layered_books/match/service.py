from ostler.words import *
from .entries.ready import Ready

class MatchService(Service):
    """A plugin that a game loads, which plays one side."""
    entries = (Ready,)
