from ostler.words import *

class AnythingElse(Entry):
    """No word, another word, or an option not listed above."""
    on = command; address = "anything else"
    gives = Shows(command, err=Exact("usage: islands generate [--size N] [--seed N] [--out FILE]"), exit=2)
