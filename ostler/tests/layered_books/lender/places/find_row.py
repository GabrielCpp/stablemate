from ostler.words import *
from ..values.item import Item
from .items_store import ItemsStore

class FindRow(Move):
    to = ItemsStore; does = "read"; within = "2 seconds"
    takes = {"id": Item.id}
    rows = ItemsStore.id
    gives = {"id": ItemsStore.id, "title": ItemsStore.title, "person": ItemsStore.person, "due": ItemsStore.due}
    answers = {"one": ours, "nothing": ours, None: "refused"}
