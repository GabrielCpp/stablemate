from ostler.words import *
from ..values.item import Item
from ..values.listing import Listing
from ..places.read_rows import ReadRows
from .store_failed import StoreFailed

class Shown(Result):
    items = [Item]

class NoneHere(Result): pass

class ListItems(Core):
    results = (Shown, NoneHere, StoreFailed)
    def run(self, out: Listing.out):
        read = yield ReadRows(out=out)
        if read.refused:
            return StoreFailed()
        return NoneHere() if not read.rows else Shown(items=read.rows)
