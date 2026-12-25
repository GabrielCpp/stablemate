from ostler.words import *

class Search(Record):
    """What the person looks for. It is kept nowhere."""
    words = Field(str, starts="")
