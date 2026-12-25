from ostler.words import *
from .guest_file import GuestFile

class ReadLines(Move):
    to = GuestFile; does = "read"; within = "2 seconds"
    gives = {"name": GuestFile.name}
    answers = {"content": seen("2026-12-24", "captures/guests.txt"),
               "nothing": seen("2026-12-24", "captures/none.txt"), None: "refused"}
