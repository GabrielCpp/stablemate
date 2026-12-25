from ostler.words import *
from .other_app import OtherApp

class PressExport(Move):
    to = OtherApp
    does = "press"
    within = "5 seconds"
    takes = {"part": Exact("Export"), "channel": "mouse"}
    answers = {"pressed": seen("2026-12-01", "captures/export.png"), None: "refused"}
