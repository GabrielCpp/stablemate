from ostler.words import *
from ..values.item import Item
from ..places.find_row import FindRow
from ..places.change_row import ChangeRow
from .no_item import NoItem
from .store_failed import StoreFailed

class Returned(Result):
    title = Item.title

class BackItem(Core):
    results = (Returned, NoItem, StoreFailed)
    def run(self, number: Item.id):
        found = yield FindRow(id=number)
        if found.refused:
            return StoreFailed()
        if found.answer == "nothing":
            return NoItem(number=number)
        changed = yield ChangeRow(id=number, person=None, due=None)
        return StoreFailed() if changed.refused else Returned(title=found.title)
