from ostler.words import *
from ..values.scan import Scan
from .scans_table import ScansTable

class DropRow(Move):
    to = ScansTable; does = "delete"; within = "5 seconds"
    takes = {"id": Scan.id}; rows = ScansTable.id
    answers = {"deleted": ours, "nothing": ours, None: "refused"}
