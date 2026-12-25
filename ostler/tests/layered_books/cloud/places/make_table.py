from ostler.words import *
from .events_table import EventsTable

class MakeTable(Move):
    to = EventsTable; does = "stand"; within = "5 minutes"
    answers = {"stands": seen("2026-12-24", "captures/table.json"), None: "refused"}
