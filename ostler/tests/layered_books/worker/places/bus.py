from ostler.words import *
from .set_aside import SetAside

class Bus(Place):
    """The queue the events arrive on."""
    at = At(line, "events queue", keeps="4 days", hides="30 seconds", tries=5, then=SetAside)
    signed_by = "nobody"
    sample = "captures/event-message.json"
