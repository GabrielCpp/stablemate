from ostler.words import *
from .person import Person

class Session(Record):
    id = Field(str, drawn="uuid 4")
    person = Person.id
