from ostler.words import *
from .tasks import Tasks

class Starts(Entry):
    """The person opens the app."""
    on = machine; address = "starts"
    gives = Goes(Tasks)
