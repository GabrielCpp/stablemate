from ostler.words import *
from ..values.item import Item
from .items import Items

class ReadItems(Move):
    to = Items; does = "read"; within = "5 seconds"
    rows = Listed(Item, by=("bought up", "folded up"), text="bytes", ties="any")
    gives = {"rows": (Items.id, Items.name, Items.bought)}
    answers = {"rows": ours, None: "refused"}
