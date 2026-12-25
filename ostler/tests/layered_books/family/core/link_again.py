from ostler.words import *
from ..values.room import Room
from ..places.open_news import OpenNews

class Linked(Result): pass

class LinkAgain(Core):
    """Waits 1, 2, 4 and then every 8 seconds, until the line is open."""
    results = (Linked,)
    def run(self, name: Room.name):
        yield Again(OpenNews(room=name), times="until it works", after=("1 second", "2 seconds", "4 seconds", "8 seconds"))
        return Linked()
