from ostler.words import *

class OtherWords(Entry):
    """No word, another word, or an option not listed above."""
    on = command; address = "anything else"
    gives = Shows(command, err=Exact("usage: family item NAME | family say ROOM NICK TEXT"), exit=2)
