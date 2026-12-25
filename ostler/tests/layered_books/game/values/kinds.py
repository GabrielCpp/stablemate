from ostler.words import *
from ..rules.names import names

class Kinds(Record):
    table = Field(dict)
    names = Field(str, by="names")
