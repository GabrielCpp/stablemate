from ostler.words import *

class Event(Record):
    id = Field(str)
    source = Field(str, least=1, longest=60)
    detail = Field(str)
