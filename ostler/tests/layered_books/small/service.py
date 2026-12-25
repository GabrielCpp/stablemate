from ostler.words import *
from .entries.sign import Sign
from .entries.read import Read
from .entries.anything_else import AnythingElse

class SmallService(Service):
    """Keeps the guest book of a shop."""
    entries = (Sign, Read, AnythingElse)
