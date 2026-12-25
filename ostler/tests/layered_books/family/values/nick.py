from ostler.words import *

class Nick(Record):
    name = Field(str, least=1, longest=20)
