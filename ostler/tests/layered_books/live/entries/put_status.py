from ostler.words import *
from ..values.parcel import Parcel
from ..core.move_parcel import MoveParcel, Moved, NotForward
from ..core.store_down import StoreDown

class PutStatus(Entry):
    on = call; address = "PUT /parcels/{id}/status"
    open_to = "everyone"
    takes = {"id": From("path", of=Parcel.id),
             "status": From("body", of=Parcel.status, wrong=NotForward)}
    runs = MoveParcel
    answers = {Moved: Shows(call, status=200, body={"status": Parcel.status}),
               NotForward: Shows(call, status=409, body={"error": Exact("A parcel only goes forward.")}),
               StoreDown: Shows(call, status=503, header={"Retry-After": "5"}, body={"error": Exact("Try again.")})}
