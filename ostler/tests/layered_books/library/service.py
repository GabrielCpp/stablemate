from ostler.words import *
from .entries.parse_amount import ParseAmount

class LibraryService(Service):
    """Functions that another program calls."""
    entries = (ParseAmount,)
    without = {"start": "the program that calls it starts it",
               "stop": "the program that calls it stops it",
               "settings": "it takes all it needs from its caller",
               "logs": "it answers its caller and prints nothing"}
