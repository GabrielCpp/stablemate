from ostler.words import *
from ..values.item import Item
from .items import Items

class TickRow(Move):
    to = Items; does = "change"; within = "5 seconds"
    takes = {"id": Item.id, "bought": Item.bought}; rows = Items.id
    changes = (Items.bought,)
    answers = {"changed": ours, "nothing": "refused", None: "refused"}
