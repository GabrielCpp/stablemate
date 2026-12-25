from ostler.words import *

class Review(Record):
    verdict = Field("allow", "stop", other="stop")
    why = Field(str, longest=200)
