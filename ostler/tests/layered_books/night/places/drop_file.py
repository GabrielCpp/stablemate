from ostler.words import *
from ..values.scan import Scan
from .scan_files import ScanFiles

class DropFile(Move):
    to = ScanFiles; does = "delete"; within = "10 seconds"
    takes = {"id": Scan.id}
    answers = {"deleted": ours, "nothing": ours, None: "refused"}
