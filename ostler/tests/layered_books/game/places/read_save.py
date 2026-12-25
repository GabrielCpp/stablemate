from ostler.words import *
from .save_file import SaveFile

class ReadSave(Move):
    to = SaveFile; does = "read"; within = "5 seconds"
    gives = {"content": SaveFile.battle}
    answers = {"content": seen("2026-12-24", "captures/one.sav"), "nothing": seen("2026-12-24", "captures/none.txt"), None: "refused"}
