from ostler.words import *

@rule((("  Milk ",), "Milk"), (("  ",), ""))
def trimmed(typed):
    """The text with the spaces around it gone."""
    return typed.strip()
