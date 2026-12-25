from ostler.words import *
from .entries.sign import Sign
from .entries.read import Read
from .entries.anything_else import AnythingElse

class SmallService(Service):
    """Keeps the guest book of a shop."""
    entries = (Sign, Read, AnythingElse)
    without = {"start": "it prints nothing and needs nothing to start",
               "stop": "each command starts and ends alone",
               "settings": "it is the same everywhere it runs",
               "logs": "it prints no line while it runs"}
