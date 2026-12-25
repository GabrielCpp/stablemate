from ostler.words import *
from ..values.item import Item
from ..values.listing import Listing
from ..core.list_items import NoneHere, Shown, ListItems
from ..core.store_failed import StoreFailed

class ListCommand(Entry):
    on = command; address = "list"
    takes = {"out": From("argument", name="--out", of=Listing.out, starts=False)}
    runs = ListItems
    answers = {Shown: Shows(command, out=Each(Listed(Item, by="as given"), Exact("{line}")), exit=0),
               NoneHere: Shows(command, out=Exact("Nothing here."), exit=0),
               StoreFailed: Shows(command, err=Exact("The list cannot be opened."), exit=1)}
