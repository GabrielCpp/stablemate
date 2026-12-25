from ostler.words import *

class Card(Record):
    key = Field(str); column = Field("to do", "doing", "done", other="to do")
