from ostler.words import *
from ..values.scan import Scan

class ScanFiles(Place):
    """The picture of each scan. The browser of the person reads it through the lent address."""
    at = At(store, type="image/jpeg", cached="1 hour")
    id = Keeps(Scan.id, unique=True)
    content = Keeps(Scan.content)
