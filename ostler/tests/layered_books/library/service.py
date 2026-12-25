from ostler.words import *
from .entries.parse_amount import ParseAmount

class LibraryService(Service):
    """Functions that another program calls."""
    entries = (ParseAmount,)
