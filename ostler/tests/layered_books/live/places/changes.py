from ostler.words import *

class Changes(Place):
    """Each copy of the server hears every change, whichever copy made it."""
    at = At(line, "parcel changes", to="all", order="as sent for one key", keeps="0 seconds")
    signed_by = "nobody"
    sample = "captures/parcel-change.json"
