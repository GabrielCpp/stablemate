from ostler.words import *
from ..core.check_sign_in import NotSignedIn, SignedIn
from ..entries.board import Board
from ..entries.sign_in import SignIn

class SignedInOnly(Around):
    entries = (Board,)
    open_to = SignedIn
    answers = {NotSignedIn: Goes(SignIn, back_to="here")}
