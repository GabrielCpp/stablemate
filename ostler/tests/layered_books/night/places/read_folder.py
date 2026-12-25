from ostler.words import *
from ..values.page_of import PageOf
from ..values.scan import Scan
from .scans_table import ScansTable

class ReadFolder(Move):
    """Twenty rows of one folder. `after` is the id of the last row the caller has."""
    to = ScansTable; does = "read"; within = "5 seconds"
    takes = {"folder": Scan.folder, "after": PageOf.after}
    rows = Listed(Scan, of=ScansTable.folder, by="id up", most=20, after=PageOf.after)
    gives = {"id": ScansTable.id, "title": ScansTable.title}
    answers = {"rows": ours, None: "refused"}
