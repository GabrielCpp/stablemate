from ostler.words import *

class AnythingElse(Entry):
    """No word, another word, or an option not listed above."""
    on = command; address = "anything else"
    gives = Shows(command, err=Exact("usage: infra apply [--region REGION]"), exit=2)
