from ostler.words import *
from .tracker_ticket import TrackerTicket

class ReadTicket(Move):
    to = TrackerTicket
    does = "send"
    takes = {"method": "GET", "path": "/issue/{key}"}
    within = "10 seconds"
    gives = {"body": (TrackerTicket.key, TrackerTicket.title, TrackerTicket.status, TrackerTicket.comments)}
    answers = {200: seen("2026-12-01", "captures/ticket.json"),
               404: seen("2026-12-01", "captures/no-ticket.json"), None: refused()}
