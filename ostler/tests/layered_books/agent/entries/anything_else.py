from ostler.words import *

class AnythingElse(Entry):
    on = command; address = "anything else"
    gives = Shows(command, err=Exact("usage: guard < CALL"), exit=64)
