from ostler.words import *
from .guest_file import GuestFile

class AddLine(Move):
    to = GuestFile; does = "append"; within = "2 seconds"
    changes = GuestFile.name
    answers = {"written": seen("2026-12-24", "captures/guests.txt"), None: "refused"}
