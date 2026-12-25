from ostler.words import *
from ..core.usage import Usage

class EveryCommand(Around):
    """How the options of each command are read."""
    entries = "all"; on = command
    again = Usage
    options = Options(unknown="anything else", equals="anything else")
