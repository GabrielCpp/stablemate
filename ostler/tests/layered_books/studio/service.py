from ostler.words import *
from .shared.every_command import EveryCommand
from .shared.bar import Bar
from .entries.studio import Studio
from .entries.no_such_page import NoSuchPage
from .entries.add_by_command import AddByCommand
from .entries.other_words import OtherWords

class StudioService(Service):
    """Keeps pictures that a person sends, with a title written by a model."""
    entries = (Studio, NoSuchPage, AddByCommand, OtherWords)
    shared = (Bar, EveryCommand)
    without = {"start": "it prints nothing and does no work of its own",
               "stop": "a picture that is sent is cut off like any other",
               "logs": "it prints no line while it runs"}
