from ostler.words import *
from ..values.packet import Packet
from .server import Server

class SendMove(Move):
    to = Server; does = "send"; within = "15 seconds"
    takes = {"message": Packet.content}
    answers = {"sent": seen("2026-12-24", "captures/battle.bin"), None: "refused"}
