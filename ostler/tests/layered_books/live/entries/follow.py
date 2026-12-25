from ostler.words import *
from ..values.parcel import Parcel
from ..places.changes import Changes

class Follow(Entry):
    """The answer stays open. A caller hears what changes from then on, and nothing from before."""
    on = call; address = "GET /parcels/changes"
    open_to = "everyone"
    gives = Shows(call, status=200, header={"Content-Type": "text/event-stream"}, stream=("change", "beat"))
    acts = (Act(Changes, "message", does=Emit(call, stream=("change", {"id": Parcel.id, "status": Parcel.status}))),
            Act(clock, "every", every="15 seconds", does=Emit(call, stream=("beat", Exact("")))))
