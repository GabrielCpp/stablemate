from ostler.words import *
from ..values.session import Session

class Sessions(Place):
    at = At(store, keeps="30 days")
    id = Keeps(Session.id, unique=True)
    person = Keeps(Session.person)
