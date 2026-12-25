from ostler.words import *
from .shared.every_call import EveryCall
from .entries.comes_back import ComesBack
from .entries.sign_in import SignIn
from .entries.home import Home
from .entries.anything_else import AnythingElse

class SigninService(Service):
    """Signs a person in through another company's page."""
    entries = (ComesBack, SignIn, Home, AnythingElse)
    shared = (EveryCall,)
    without = {"start": "it prints nothing and does no work of its own",
               "stop": "a call that runs is cut off like any other",
               "logs": "it prints no line while it runs"}
