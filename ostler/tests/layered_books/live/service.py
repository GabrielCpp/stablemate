from ostler.words import *
from .entries.put_status import PutStatus
from .entries.follow import Follow
from .entries.each_night import EachNight
from .entries.anything_else import AnythingElse
from .entries.add_by_command import AddByCommand
from .entries.other_words import OtherWords

class LiveService(Service):
    """Shows each visitor what another person writes, while they write it."""
    entries = (PutStatus, Follow, EachNight, AnythingElse, AddByCommand, OtherWords)
