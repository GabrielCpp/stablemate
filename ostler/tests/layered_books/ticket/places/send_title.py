from ostler.words import *
from ..values.ticket import Ticket
from .tracker_ticket import TrackerTicket

class SendTitle(Move):
    to = TrackerTicket
    does = "send"
    takes = {"method": "PUT", "path": "/issue/{key}", "body": {"fields.summary": Ticket.title}}
    changes = (TrackerTicket.title,)
    within = "10 seconds"
    answers = {204: seen("2026-12-01", "captures/renamed.json"),
               400: refused(seen("2026-12-01", "captures/refused.json"), reason="errorMessages.0",
                            otherwise=Exact("the tracker gave no reason")),
               None: refused(reason=Exact("the tracker did not answer"))}
