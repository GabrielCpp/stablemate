from ostler.words import *

class Comment(Record):
    author = Field(str)
    text = Field(str)
