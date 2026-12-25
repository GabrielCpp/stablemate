from ostler.words import *

class Island(Record):
    size = Field(int, least=8, most=256)
    seed = Field(int)
    rows = Field([str])
