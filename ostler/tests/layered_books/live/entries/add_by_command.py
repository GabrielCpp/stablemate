from ostler.words import *
from ..core.new_parcel import Made, NewParcel
from ..core.store_down import StoreDown

class AddByCommand(Entry):
    on = command; address = "parcels add"
    runs = NewParcel
    answers = {Made: Shows(command, out=Exact("{id}"), exit=0),
               StoreDown: Shows(command, err=Exact("Try again."), exit=1)}
