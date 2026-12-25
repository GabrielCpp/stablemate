from ostler.words import *
from ..values.room import Room
from .news import News

class TellRoom(Move):
    to = News; does = "send"; within = "1 second"
    takes = {"room": Room.name, "kind": "new"}
    answers = {"sent": seen("2026-12-24", "captures/news.json"), None: "refused"}
