from ostler.words import *

class AnythingElse(Entry):
    on = command; address = "anything else"
    gives = Shows(command, err=Exact("usage: guest sign NAME | guest list"), exit=2)
