from ostler.words import *
from ..values.item import Item
from .items_store import ItemsStore

class ChangeRow(Move):
    to = ItemsStore; does = "change"; within = "2 seconds"
    takes = {"id": Item.id, "person": Item.person, "due": Item.due}
    rows = ItemsStore.id
    changes = (ItemsStore.person, ItemsStore.due)
    answers = {"changed": ours, "nothing": ours, None: "refused"}
