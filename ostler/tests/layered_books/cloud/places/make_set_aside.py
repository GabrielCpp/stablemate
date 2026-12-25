from ostler.words import *
from .set_aside_queue import SetAsideQueue

class MakeSetAside(Move):
    to = SetAsideQueue; does = "stand"; within = "5 minutes"
    answers = {"stands": seen("2026-12-24", "captures/queue.json"), None: "refused"}
