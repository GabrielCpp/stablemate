from ostler.words import *
from ..values.ticket import Ticket
from ..places.read_ticket import ReadTicket

class TicketFound(Result): ticket = Ticket

class NoTicket(Result): pass

class Unreachable(Result): pass

class OpenTicket(Core):
    """Reads one ticket."""
    results = (TicketFound, NoTicket, Unreachable)
    def run(self, key: Ticket.key):
        read = yield ReadTicket(key=key)
        if read.refused:
            return Unreachable()
        return NoTicket() if read.answer == 404 else TicketFound(ticket=read)
