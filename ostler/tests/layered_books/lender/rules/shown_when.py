from ostler.words import *
from ..values.item import Item
from ..values.listing import Listing

@rule(((False, None), True), ((False, "Ana"), True), ((True, None), False), ((True, ""), False), ((True, "Ana"), True))
def shown_when(out: Listing.out, person: Item.person):
    """Every item, or only the items on loan when the list is asked for them. An empty name is not on loan."""
    return not out or bool(person)
