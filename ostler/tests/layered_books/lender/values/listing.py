from ostler.words import *

class Listing(Record):
    """Whether the list shows only the things on loan."""
    out = Field(bool, starts=False)
