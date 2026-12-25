from ostler.words import *
from ..values.card import Card
from .worker import Worker

class Ask(Move):
    to = Worker; does = "run"; takes = {"arguments": ("ask", Card.key)}
    within = "20 seconds"
    answers = {0: seen("2026-12-01", "captures/ask.txt"), None: "refused"}
