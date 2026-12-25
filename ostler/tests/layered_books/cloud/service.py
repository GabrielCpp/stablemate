from ostler.words import *
from .entries.apply import Apply
from .entries.anything_else import AnythingElse

class CloudService(Service):
    """The machines, the store of files and the names that the other services stand on."""
    entries = (Apply, AnythingElse)
