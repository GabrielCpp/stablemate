from ostler.words import *
from .server import Server

class ReadCards(Move):
    to = Server; does = "send"; within = "10 seconds"
    takes = {"method": "GET", "path": "/cards"}; gives = {"body": (Server.key, Server.column)}
    answers = {200: seen("2026-12-01", "captures/cards.json"), None: refused()}
