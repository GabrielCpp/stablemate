from ostler.words import *
from ..values.page_of import PageOf
from ..values.scan import Scan
from ..places.read_folder import ReadFolder
from .store_down import StoreDown

class OnePage(Result): scans = [Scan]

class ShowFolder(Core):
    results = (OnePage, StoreDown)
    def run(self, folder: Scan.folder, after: PageOf.after):
        page_ = yield ReadFolder(folder=folder, after=after)
        return StoreDown() if page_.refused else OnePage(scans=page_.rows)
