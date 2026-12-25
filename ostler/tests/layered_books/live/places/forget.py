from ostler.words import *
from ..values.parcel import Parcel
from .parcels import Parcels

@rule((("delivered", "2026-10-01T00:00:00Z", "2026-11-24T03:10:00Z"), True), (("waiting", "2026-10-01T00:00:00Z", "2026-11-24T03:10:00Z"), False), (("delivered", "2026-11-24T03:10:00Z", "2026-11-24T03:10:00Z"), False))
def over(status: Parcel.status, changed_at: Parcel.changed_at, before: Parcel.changed_at):
    """A parcel that came long ago is forgotten."""
    return status == "delivered" and changed_at < before

class Forget(Move):
    to = Parcels; does = "delete"; within = "60 seconds"
    takes = {"before": Parcel.changed_at}
    rows = Listed(Parcel, of=over, by="changed_at up", ties="id up", most=1000)
    answers = {"deleted": ours, "nothing": ours, None: "refused"}
