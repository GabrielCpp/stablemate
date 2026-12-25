from ostler.words import *
from .shared.every_call import EveryCall
from .entries.put_status import PutStatus
from .entries.follow import Follow
from .entries.each_night import EachNight
from .entries.anything_else import AnythingElse
from .entries.add_by_command import AddByCommand
from .entries.other_words import OtherWords

class LiveService(Service):
    """Shows each visitor what another person writes, while they write it."""
    entries = (PutStatus, Follow, EachNight, AnythingElse, AddByCommand, OtherWords)
    shared = (EveryCall,)
    without = {"start": "it prints nothing and needs nothing to start",
               "stop": "a follower opens the stream again by itself",
               "settings": "it is the same everywhere it runs",
               "logs": "it prints no line while it runs"}
