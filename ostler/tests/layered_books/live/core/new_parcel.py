from ostler.words import *
from ..values.parcel import Parcel
from ..places.add_parcel import AddParcel
from .store_down import StoreDown

class Made(Result): id = Parcel.id

class NewParcel(Core):
    results = (Made, StoreDown)
    def run(self):
        added = yield AddParcel(status="waiting")
        return StoreDown() if added.refused else Made(id=added.id)
