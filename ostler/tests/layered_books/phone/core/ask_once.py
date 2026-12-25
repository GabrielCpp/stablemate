from ostler.words import *
from ..places.ask_to_notify import AskToNotify

class Allowed(Result): pass

class NotAllowed(Result): pass

class AskOnce(Core):
    results = (Allowed, NotAllowed)
    def run(self):
        said = yield AskToNotify()
        return Allowed() if said.answer == "allowed" else NotAllowed()
