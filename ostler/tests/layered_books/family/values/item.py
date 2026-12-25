from ostler.words import *
from ..rules.folded import folded

class Item(Record):
    """One thing on the list that a family shares."""
    id = Field(str, drawn="uuid 4")
    name = Field(str, least=1, longest=60)
    folded = Field(str)
    bought = Field(bool, starts=False)
