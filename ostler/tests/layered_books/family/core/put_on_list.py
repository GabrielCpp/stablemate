from ostler.words import *
from ..values.item import Item
from ..rules.folded import folded
from ..places.add_item import AddItem

@rule((("  Milk ",), "Milk"), (("   ",), None))
def trimmed(typed):
    return typed.strip() or None

class Added(Result): pass

class NoName(Result): pass

class Repeated(Result): pass

class NotAdded(Result): pass

class PutOnList(Core):
    """The table refuses a second name by itself, so two people who add Milk at once leave one Milk."""
    results = (Added, NoName, Repeated, NotAdded)
    def run(self, typed: Item.name):
        name = trimmed(typed)
        if name is None:
            return NoName()
        added = yield AddItem(name=name, folded=folded(name), bought=False)
        if added.refused:
            return NotAdded()
        return Repeated() if added.answer == "taken" else Added()
