from ostler.words import *
from .mod_file import ModFile

class ReadMods(Move):
    """Every mod, by the bytes of its folder's name. A file that is no JSON is passed over."""
    to = ModFile; does = "read"; within = "5 seconds"
    rows = Listed(ModFile, by="mod up", text="bytes")
    gives = {"content": ModFile.table}
    answers = {"content": seen("2026-12-24", "captures/units.json"), "nothing": seen("2026-12-24", "captures/none.txt"), None: "refused"}
