from ostler.words import *
from ..core.ask_slowly import AskSlowly
from ..core.done import Done
from ..core.late import Late
from ..values.card import Card

class AskCards(Entry):
    on = command; address = "ask"; runs = AskSlowly
    takes = {"cards": From("argument", name="card", of=[Card.key], starts=())}
    answers = {Done: Shows(command, exit=0), Late: Shows(command, err=Exact("The worker did not answer."), exit=1)}
