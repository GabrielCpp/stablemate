from ostler.words import *
from .shared.every_command import EveryCommand
from .shared.signed_in_only import SignedInOnly
from .entries.sign_in import SignIn
from .entries.board import Board
from .entries.listens import Listens
from .entries.export import Export
from .entries.ask_cards import AskCards
from .entries.anything_else import AnythingElse
from .entries.no_such_page import NoSuchPage

class WiderService(Service):
    """A board of cards that a person drags, filters and opens."""
    entries = (AskCards, SignIn, Board, Listens, Export, AnythingElse, NoSuchPage)
    shared = (SignedInOnly, EveryCommand)
    without = {"stop": "a card that is saved is kept before it is answered",
               "logs": "it prints no line while it runs"}
