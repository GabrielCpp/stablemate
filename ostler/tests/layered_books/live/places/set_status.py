from ostler.words import *
from ..values.parcel import Parcel
from .parcels import Parcels

@rule((("waiting", "on its way"), True), (("on its way", "delivered"), True), (("delivered", "waiting"), False), (("waiting", "waiting"), False), (("waiting", "delivered"), True))
def a_step_on(status: Parcel.status, wanted: Parcel.status):
    """A status only goes forward. It may jump over one."""
    order = ("waiting", "on its way", "delivered")
    return order.index(wanted) > order.index(status)

class SetStatus(Move):
    to = Parcels; does = "change"; within = "5 seconds"
    takes = {"id": Parcel.id, "wanted": Parcel.status}; rows = Parcels.id
    only_if = a_step_on
    changes = (Parcels.status, Parcels.changed_at)
    answers = {"changed": ours, "nothing": ours, None: "refused"}
