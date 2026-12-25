from ostler.words import *
from ..values.guest import Guest
from ..core.sign_book import NotKept, SignBook, Welcomed

@rule((("  Ana ",), "Ana"), (("  ",), ""))
def trimmed(typed):
    """The text with the spaces around it gone."""
    return typed.strip()

class BadName(Result): pass

class Sign(Entry):
    on = command; address = "guest sign NAME"
    takes = {"name": From("argument", name="NAME", of=Guest.name, check=trimmed, wrong=BadName)}
    runs = SignBook
    answers = {Welcomed: Shows(command, out=Exact("Welcome, {name}."), exit=0),
               BadName: Shows(command, err=Exact("A name has 1 to 40 letters."), exit=2),
               NotKept: Shows(command, err=Exact("The book cannot be written."), exit=1)}
