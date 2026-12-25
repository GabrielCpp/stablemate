from ostler.words import *

class SetAside(Place):
    """Messages that failed five times, and messages nobody can read."""
    read_by = "a person on call"
    at = At(line, "events queue, set aside", keeps="14 days")
    signed_by = "nobody"
    sample = "captures/event-message.json"
