from ostler.words import *
from .events_queue import EventsQueue

class MakeQueue(Move):
    to = EventsQueue; does = "stand"; within = "5 minutes"
    answers = {"stands": seen("2026-12-24", "captures/queue.json"), None: "refused"}
