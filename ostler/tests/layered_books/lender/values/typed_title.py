from ostler.words import *

class TypedTitle(Record):
    """The title as the person typed it, before the spaces around it are taken away."""
    text = Field(str)
