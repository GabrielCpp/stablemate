from ostler.words import *
from ..values.nick import Nick

class NickStore(Place):
    """The browser keeps it, so the person is known at the next visit."""
    at = At(store, "each browser", keeps="until the person clears it")
    name = Keeps(Nick.name)
