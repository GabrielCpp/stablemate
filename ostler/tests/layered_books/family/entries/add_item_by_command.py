from ostler.words import *
from ..values.item import Item
from ..core.put_on_list import Added, NoName, NotAdded, PutOnList, Repeated

class AddItemByCommand(Entry):
    on = command; address = "family item NAME"
    takes = {"typed": From("argument", name="NAME", of=Item.name, wrong=NoName)}
    runs = PutOnList
    answers = {Added: Shows(command, exit=0),
               NoName: Shows(command, err=Exact("Write a name first"), exit=2),
               Repeated: Shows(command, err=Exact("Already on the list"), exit=1),
               NotAdded: Shows(command, err=Exact("Not added"), exit=1)}
