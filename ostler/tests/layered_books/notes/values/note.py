from ostler.words import *
from .person import Person

class Note(Record):
    id = Field(str, drawn="uuid 4")
    owner = Field(Person.id)
    title = Field(str, least=1, longest=80)
    archived = Field(bool, starts=False)
