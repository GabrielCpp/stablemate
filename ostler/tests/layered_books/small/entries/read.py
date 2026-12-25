from ostler.words import *
from ..values.guest import Guest
from ..core.list_guests import AllGuests, CannotRead, ListGuests, NoneYet

class Read(Entry):
    on = command; address = "guest list"
    runs = ListGuests
    answers = {AllGuests: Shows(command, out=Each(Listed(Guest, by="as given"), Exact("{name}")), exit=0),
               NoneYet: Shows(command, out=Exact("Nobody yet."), exit=0),
               CannotRead: Shows(command, err=Exact("The book cannot be read."), exit=1)}
