from ostler.words import *
from ..values.room import Room
from .news import News

class OpenNews(Move):
    to = News; does = "open"; within = "5 seconds"
    takes = {"room": Room.name}
    answers = {"open": seen("2026-12-24", "captures/news.json"), None: "refused"}
