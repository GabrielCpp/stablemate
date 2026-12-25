from ostler.words import *

class Task(Record):
    id = Field(str)
    title = Field(str, least=1, longest=80)
    done = Field(bool, starts=False)
