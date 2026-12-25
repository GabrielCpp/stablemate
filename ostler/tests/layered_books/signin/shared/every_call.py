from ostler.words import *

class EveryCall(Around):
    """How each call is read."""
    entries = "all"; on = call
    under = ""
    again = "first"
    other_method = "anything else"
    origins = "not looked at"
