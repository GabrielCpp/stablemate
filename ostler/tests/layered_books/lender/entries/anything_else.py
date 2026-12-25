from ostler.words import *

class AnythingElse(Entry):
    """No word at all, or a first word that is not add, lend, back or list, or list with an option other than --out."""
    on = command; address = "anything else"
    gives = Shows(command, err=Exact("usage: lender add TITLE | lend ID PERSON [--days N] | back ID | list [--out]"), exit=2)
