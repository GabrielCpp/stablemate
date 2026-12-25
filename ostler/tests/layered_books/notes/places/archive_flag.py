from ostler.words import *
from ..values.person import Person
from .flags import Flags

class ArchiveFlag(Move):
    to = Flags
    does = "call"
    takes = {"key": "archive-notes", "person": Person.id, "otherwise": False}
    within = "1 second"
    answers = {"on": seen("2026-12-24", "captures/flags.json"),
               "off": seen("2026-12-24", "captures/flags.json"),
               None: "off"}
