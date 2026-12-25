from ostler.words import *

class Guest(Record):
    """One person who signed the guest book."""
    name = Field(str, least=1, longest=40)
