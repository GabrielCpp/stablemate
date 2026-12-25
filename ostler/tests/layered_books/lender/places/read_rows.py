from ostler.words import *
from ..values.item import Item
from ..values.listing import Listing
from ..rules.shown_when import shown_when
from .items_store import ItemsStore

class ReadRows(Move):
    to = ItemsStore; does = "read"; within = "2 seconds"
    takes = {"out": Listing.out}
    rows = Listed(Item, of=shown_when, by="title up", text="letters", ties="id up")
    answers = {"rows": ours, None: "refused"}
