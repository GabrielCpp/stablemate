from ostler.words import *

class Loan(Record):
    """How many days a thing is lent for: one to ninety, fourteen when nobody says."""
    days = Field(int, least=1, most=90, starts=14)
