from ostler.words import *

@rule((({"wolf": {}, "archer": {}},), "archer, wolf"), (({},), ""))
def names(table):
    """The names of the units, by their letters."""
    return ", ".join(sorted(table))
