from ostler.words import *
from ..values.ticket import Ticket
from .tracker_ticket import TrackerTicket

class TicketFile(Place):
    """A copy on the person's disk."""
    at = At(file, "~/acme/tickets/{key}.json")
    copy_of = TrackerTicket
    read_by = "the person's own tools"
    sample = "captures/ticket-file.json"
    others = "kept"
    absent = "made"
    damaged = "left"
    title = Keeps(Ticket.title, "title")
