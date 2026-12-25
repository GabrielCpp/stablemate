from ostler.words import *
from ..values.parcel import Parcel

class Parcels(Place):
    at = At(store)
    id = Keeps(Parcel.id, unique=True)
    status = Keeps(Parcel.status)
    changed_at = Keeps(Parcel.changed_at)
    read_by = "the labels app"
