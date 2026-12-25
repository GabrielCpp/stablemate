from ostler.words import *

class Room(Record):
    name = Field(str, shape="[a-z]{1,20}")
