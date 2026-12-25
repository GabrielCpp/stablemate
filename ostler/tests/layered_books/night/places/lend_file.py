from ostler.words import *
from ..values.scan import Scan
from .scan_files import ScanFiles

class LendFile(Move):
    """The address opens the file with no sign-in, for ten minutes."""
    to = ScanFiles; does = "lend"; within = "5 seconds"
    takes = {"id": Scan.id, "lasts": "10 minutes"}
    gives = {"address": str}
    answers = {"address": ours, "nothing": ours, None: "refused"}
