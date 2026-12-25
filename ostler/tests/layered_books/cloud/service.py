from ostler.words import *
from .entries.apply import Apply
from .entries.anything_else import AnythingElse

class CloudService(Service):
    """The machines, the store of files and the names that the other services stand on."""
    entries = (Apply, AnythingElse)
    without = {"start": "each command starts and ends alone",
               "stop": "each command starts and ends alone",
               "logs": "what a command prints is its answer"}
