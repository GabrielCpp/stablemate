from ostler.words import *
from ..rules.says import says

class AnythingElse(Entry):
    """Any method and path that no entry above has."""
    on = call; address = "anything else"; open_to = "everyone"
    gives = Shows(call, status=404, body=says("no such address"))
