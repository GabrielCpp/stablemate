from ostler.words import *
from .entries.add_command import AddCommand
from .entries.lend_command import LendCommand
from .entries.back_command import BackCommand
from .entries.list_command import ListCommand
from .entries.anything_else import AnythingElse

class LenderService(Service):
    """Keeps a list of things lent out, who has each one and until which day."""
    entries = (AddCommand, LendCommand, BackCommand, ListCommand, AnythingElse)
