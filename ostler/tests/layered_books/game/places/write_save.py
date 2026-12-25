from ostler.words import *
from .save_file import SaveFile

class WriteSave(Move):
    to = SaveFile; does = "write"; within = "5 seconds"
    changes = SaveFile.battle
    answers = {"written": seen("2026-12-24", "captures/one.sav"), None: "refused"}
