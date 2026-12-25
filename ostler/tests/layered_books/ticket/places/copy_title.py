from ostler.words import *
from .ticket_file import TicketFile

class CopyTitle(Move):
    to = TicketFile
    does = "write"
    within = "1 second"
    changes = (TicketFile.title,)
    answers = {"written": seen("2026-12-01", "captures/ticket-file.json"), None: "ignored"}
