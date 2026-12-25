from ostler.words import *

@rule((("  Ana ",), "Ana"), (("  ",), ""))
def trimmed(typed):
    """The text with the spaces around it gone."""
    return typed.strip()
