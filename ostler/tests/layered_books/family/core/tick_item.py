from ostler.words import *
from ..values.item import Item
from ..places.tick_row import TickRow

class Ticked(Result): pass

class NotTicked(Result): pass

class TickItem(Core):
    results = (Ticked, NotTicked)
    def run(self, id: Item.id, bought: Item.bought):
        done = yield TickRow(id=id, bought=bought)
        return NotTicked() if done.refused else Ticked()
