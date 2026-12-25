from ostler.words import *

@rule((("Milk",), "milk"), (("Straße",), "strasse"))
def folded(name):
    """Two names are one when they fold to the same text."""
    return name.casefold()
