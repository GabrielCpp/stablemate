from ostler.words import *
from ..values.run import Run
from ..values.scan import Scan
from .scans_table import ScansTable

@rule((("2026-12-24T07:59:59Z", "2026-12-24T08:00:00Z"), True), (("2026-12-24T08:00:00Z", "2026-12-24T08:00:00Z"), False))
def is_over(kept_until: Scan.kept_until, due: Run.due):
    """A scan is kept up to its last moment, and that moment counts as kept. Both times are UTC in one shape, so the earlier one is the smaller text."""
    return kept_until < due

class FindOver(Move):
    to = ScansTable; does = "read"; within = "10 seconds"
    takes = {"due": Run.due}
    rows = Listed(Scan, of=is_over, by="kept_until up", ties="id up", most=500)
    gives = {"id": ScansTable.id}
    answers = {"rows": ours, None: "refused"}
