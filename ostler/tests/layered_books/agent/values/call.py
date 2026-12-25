from ostler.words import *

class Call(Record):
    """What the coding agent is about to do."""
    tool = Field(str)
    command = Field(str)
