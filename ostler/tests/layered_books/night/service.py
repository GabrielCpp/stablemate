from ostler.words import *
from .shared.every_call import EveryCall
from .entries.each_night import EachNight
from .entries.get_folder import GetFolder
from .entries.get_file import GetFile
from .entries.anything_else import AnythingElse
from .entries.add_by_command import AddByCommand
from .entries.other_words import OtherWords

class NightService(Service):
    """Does the night's work from a queue and a clock, with nobody looking."""
    entries = (EachNight, GetFolder, GetFile, AnythingElse, AddByCommand, OtherWords)
    shared = (EveryCall,)
    without = {"start": "it prints nothing and needs nothing to start",
               "stop": "a night's work goes on where the last one stopped",
               "settings": "it is the same everywhere it runs"}
