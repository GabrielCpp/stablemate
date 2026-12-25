from ostler.words import *

class News(Place):
    """One line for each room. It says that something changed and not what."""
    at = At(line, "rooms/{room}", to="all", order="as sent", keeps="0 seconds")
    signed_by = "nobody"
    sample = "captures/news.json"
