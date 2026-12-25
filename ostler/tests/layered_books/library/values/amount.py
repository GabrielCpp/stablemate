from ostler.words import *

class Amount(Record):
    text = Field(str)
    cents = Field(int)
