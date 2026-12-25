from ostler.words import *

class Seat(Record):
    player = Field(str)
    x = Field(int, least=0, most=63)
    y = Field(int, least=0, most=63)
    ready = Field(bool, starts=False)
