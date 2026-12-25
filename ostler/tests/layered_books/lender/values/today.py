from ostler.words import *

class Today(Record):
    """The calendar day the command runs on, as the clock of the machine reads it."""
    day = Field(str, drawn="clock", shape="2026-01-31")
