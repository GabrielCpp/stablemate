from ostler.words import *
from .entries.list_page import ListPage
from .entries.room_page import RoomPage
from .entries.no_page import NoPage
from .entries.add_item_by_command import AddItemByCommand
from .entries.say_by_command import SayByCommand
from .entries.other_words import OtherWords

class FamilyService(Service):
    """A home's shared list and its chat, open in many browsers at once."""
    entries = (ListPage, RoomPage, NoPage, AddItemByCommand, SayByCommand, OtherWords)
    without = {"start": "it prints nothing and needs nothing to start",
               "stop": "each message is kept before it is answered",
               "settings": "it is the same everywhere it runs",
               "logs": "it prints no line while it runs"}
