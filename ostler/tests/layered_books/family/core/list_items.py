from ostler.words import *
from ..values.item import Item
from ..places.read_items import ReadItems

class Listing(Result): items = [Item]

class NoListing(Result): pass

class ListItems(Core):
    results = (Listing, NoListing)
    def run(self):
        read = yield ReadItems()
        return NoListing() if read.refused else Listing(items=read.rows)
