from ostler.words import *
from ..values.item import Item

class ItemsStore(Place):
    """The things the lender keeps, one row each, in the order they were added."""
    at = At(store)
    id = Keeps(Item.id, unique=True)
    title = Keeps(Item.title)
    person = Keeps(Item.person)
    due = Keeps(Item.due)
