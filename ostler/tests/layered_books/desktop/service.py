from ostler.words import *
from .entries.cards import Cards
from .entries.starts import Starts
from .entries.no_such_page import NoSuchPage

class DesktopService(Service):
    """A window that shows a file and saves what a person changes in it."""
    entries = (Cards, Starts, NoSuchPage)
