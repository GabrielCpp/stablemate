from ostler.words import *
from ..values.item import Item
from ..values.typed_title import TypedTitle
from ..rules.trimmed import trimmed
from ..places.add_row import AddRow
from .store_failed import StoreFailed

class Added(Result):
    id = Item.id
    title = Item.title

class BadTitle(Result): pass

class AddTitle(Core):
    results = (Added, BadTitle, StoreFailed)
    def run(self, text: TypedTitle.text):
        title = trimmed(text)
        if not 1 <= len(title) <= 80:
            return BadTitle()
        added = yield AddRow(title=title, person=None, due=None)
        return StoreFailed() if added.refused else Added(id=added.id, title=title)
