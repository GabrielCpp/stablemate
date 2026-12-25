from ostler.words import *
from .entries.cards import Cards
from .entries.starts import Starts
from .entries.no_such_page import NoSuchPage

class DesktopService(Service):
    """A window that shows a file and saves what a person changes in it."""
    entries = (Cards, Starts, NoSuchPage)
    without = {"stop": "closing the window ends it and nothing runs behind",
               "settings": "it is the same on every machine",
               "logs": "a person has no place to read one"}
