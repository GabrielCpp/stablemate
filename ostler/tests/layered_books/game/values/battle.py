from ostler.words import *
from .unit import Unit

class Battle(Record):
    turn = Field(int, starts=1, least=1, most=65535)
    to_move = Field(Unit.id, by="the_next")
    units = Field([Unit])
