from ostler.words import *
from ..values.scan import Scan

class ScansTable(Place):
    """What is known of each scan."""
    at = At(store)
    id = Keeps(Scan.id, unique=True)
    title = Keeps(Scan.title)
    folder = Keeps(Scan.folder)
    kept_until = Keeps(Scan.kept_until)
