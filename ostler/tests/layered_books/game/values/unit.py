from ostler.words import *

class Unit(Record):
    id = Field(int, least=1, most=65535)
    side = Field(int, least=0, most=1)
    x = Field(int, least=0, most=16)
    y = Field(int, least=0, most=10)
    left = Field(int, least=0, most=9999)
