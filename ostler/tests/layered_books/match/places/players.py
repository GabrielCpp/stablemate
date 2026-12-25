from ostler.words import *

class Players(Place):
    """One open line per player."""
    at = At(line, "players/{to}", to="one", order="as sent", keeps="0 seconds")
    signed_by = "nobody"
    sample = "captures/view.json"
