from ostler.words import *
from .entries.generate_command import GenerateCommand
from .entries.anything_else import AnythingElse

class MapsService(Service):
    """Makes a game map from a number, the same map for the same number."""
    entries = (GenerateCommand, AnythingElse)
