from ostler.words import *
from ..places.ask import Ask
from ..places.ping import Ping
from ..values.card import Card
from .done import Done
from .late import Late

class AskSlowly(Core):
    """Waits for the worker, then asks about four cards at a time."""
    results = (Done, Late)
    def run(self, cards: [Card.key]):
        with Alone("worker", within="5 seconds", across="app", waiting=8) as turn:
            if turn.late:
                return Late()
            up = yield Until(Ping(), every="1 second", within="60 seconds")
            if up.late:
                return Late()
            yield Wait("2 seconds", "5 seconds")
            asked = yield ForEach(cards, Ask, at_most=4)
        return Late() if asked.refused else Done()
