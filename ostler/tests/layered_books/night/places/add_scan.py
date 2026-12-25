from ostler.words import *
from ..values.scan import Scan
from .scans_table import ScansTable

class AddScan(Move):
    to = ScansTable; does = "add"; within = "5 seconds"
    takes = {"id": Scan.id}
    changes = (ScansTable.id, ScansTable.title, ScansTable.folder, ScansTable.kept_until)
    answers = {"added": ours, None: "refused"}
