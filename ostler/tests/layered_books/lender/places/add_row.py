from ostler.words import *
from ..values.item import Item
from .items_store import ItemsStore

class AddRow(Move):
    to = ItemsStore; does = "add"; within = "2 seconds"
    takes = {"title": Item.title, "person": Item.person, "due": Item.due}
    gives = {"id": ItemsStore.id}
    changes = (ItemsStore.id, ItemsStore.title, ItemsStore.person, ItemsStore.due)
    answers = {"added": ours, None: "refused"}
