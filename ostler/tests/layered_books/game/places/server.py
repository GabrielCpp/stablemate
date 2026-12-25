from ostler.words import *
from ..values.server_address import server_address

class Server(Place):
    """The other end of the game's own connection."""
    at = At(line, server_address, order="as sent")
    signed_by = "nobody"
    sample = "captures/battle.bin"
