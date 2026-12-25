from ostler.words import *
from ..values.parcel import Parcel
from .changes import Changes

class Tell(Move):
    to = Changes; does = "send"; within = "1 second"
    takes = {"id": Parcel.id, "status": Parcel.status}
    answers = {"sent": seen("2026-12-24", "captures/parcel-change.json"), None: "refused"}
