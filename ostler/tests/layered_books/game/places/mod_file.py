from ostler.words import *
from ..values.kinds import Kinds

class ModFile(Place):
    """What one mod says of the units. Players write these."""
    at = At(file, "mods/{mod}/units.json")
    read_by = "the player who writes the mod"
    damaged = "skipped"
    sample = "captures/units.json"
    table = Keeps(Kinds.table, "whole file")
