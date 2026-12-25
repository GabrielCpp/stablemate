from ostler.words import *
from .shared.every_command import EveryCommand
from .entries.generate_command import GenerateCommand
from .entries.anything_else import AnythingElse

class MapsService(Service):
    """Makes a game map from a number, the same map for the same number."""
    entries = (GenerateCommand, AnythingElse)
    shared = (EveryCommand,)
    without = {"start": "each command starts and ends alone",
               "stop": "each command starts and ends alone",
               "settings": "it is the same on every machine",
               "logs": "what a command prints is its answer"}
