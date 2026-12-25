from ostler.words import *
from .comment import Comment

class Ticket(Record):
    key = Field(str)
    title = Field(str)
    status = Field("To do", "In progress", "Done", other="as it is")
    comments = Field([Comment])
