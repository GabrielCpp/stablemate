from ostler.words import *

class Card(Record):
    key = Field(str)
    title = Field(str, longest=200)
    text = Field(str)
