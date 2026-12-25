from ostler.words import *
from ..values.scan import Scan
from .scan_files import ScanFiles

class AddFile(Move):
    to = ScanFiles; does = "add"; within = "30 seconds"
    takes = {"id": Scan.id}
    changes = (ScanFiles.id, ScanFiles.content)
    answers = {"added": ours, None: "refused"}
