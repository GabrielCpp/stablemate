from ostler.words import *
from .entries.ticket_page import TicketPage
from .entries.no_such_page import NoSuchPage

class TicketService(Service):
    """Shows a ticket and lets a person change its title."""
    entries = (TicketPage, NoSuchPage)
