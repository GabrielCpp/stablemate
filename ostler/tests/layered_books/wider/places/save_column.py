from ostler.words import *
from ..values.card import Card
from .server import Server

class SaveColumn(Move):
    to = Server; does = "send"; within = "10 seconds"
    takes = {"method": "PUT", "path": "/cards/{key}", "body": {"column": Card.column}}; changes = Server.column
    answers = {204: seen("2026-12-01", "captures/moved.txt"), None: refused()}
