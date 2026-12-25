from ostler.words import *
from .entries.ticket_page import TicketPage
from .entries.no_such_page import NoSuchPage

class TicketService(Service):
    """Shows a ticket and lets a person change its title."""
    entries = (TicketPage, NoSuchPage)
    without = {"start": "it is a page and a browser opens it",
               "stop": "it is a page and a browser closes it",
               "logs": "it prints no line while it runs"}
