from ostler.words import *

class OtherWords(Entry):
    """No word, another word, or an option not listed above."""
    on = command; address = "anything else"
    gives = Shows(command, err=Exact("usage: studio add FILE --title TITLE [--size SIZE] [--framed] [--note NOTE]"), exit=2)
