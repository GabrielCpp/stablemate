from ostler.words import *

class EveryCommand(Around):
    """How the options of each command are read."""
    entries = "all"; on = command
    again = "last"
    options = Options(unknown="anything else", equals="read")
