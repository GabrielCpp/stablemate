from ostler.words import *

class AnythingElse(Entry):
    on = call; address = "anything else"
    open_to = "everyone"
    gives = Shows(call, status=404, body={"error": Exact("Nothing here.")})
