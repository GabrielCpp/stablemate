from ostler.words import *
from .entries.comes_back import ComesBack
from .entries.sign_in import SignIn
from .entries.home import Home
from .entries.anything_else import AnythingElse

class SigninService(Service):
    """Signs a person in through another company's page."""
    entries = (ComesBack, SignIn, Home, AnythingElse)
