from ostler.words import *
from ..values.card import Card
from ..places.save_column import SaveColumn
from .done import Done
from .late import Late

class MoveCard(Core):
    results = (Done, Late)
    def run(self, key: Card.key, column: Card.column):
        saved = yield SaveColumn(key=key, column=column)
        return Late() if saved.refused else Done()
