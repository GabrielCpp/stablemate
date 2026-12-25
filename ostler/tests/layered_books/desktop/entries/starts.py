from ostler.words import *
from .cards import Cards

class Starts(Entry):
    """The person opens the app."""
    on = machine; address = "starts"
    gives = Goes(Cards)
