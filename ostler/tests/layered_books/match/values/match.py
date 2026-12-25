from ostler.words import *
from .seat import Seat
from .turn import Turn

class Match(Record):
    id = Field(str, drawn="counted")
    seats = Field([Seat])
    turn = Field(Turn.number)
