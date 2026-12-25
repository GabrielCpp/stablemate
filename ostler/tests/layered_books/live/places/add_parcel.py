from ostler.words import *
from ..values.parcel import Parcel
from .parcels import Parcels

class AddParcel(Move):
    to = Parcels; does = "add"; within = "5 seconds"
    takes = {"status": Parcel.status}
    changes = (Parcels.id, Parcels.status, Parcels.changed_at)
    answers = {"added": ours, None: "refused"}
