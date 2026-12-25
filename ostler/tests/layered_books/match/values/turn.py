from ostler.words import *

class Turn(Record):
    number = Field(int, starts=1, least=1)
    seconds = Field(int, starts=60, least=0)
