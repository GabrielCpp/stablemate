from ostler.words import *
from ..values.scan import Scan
from ..places.add_file import AddFile
from ..places.add_scan import AddScan
from .store_down import StoreDown

class Kept(Result): id = Scan.id

class KeepScan(Core):
    results = (Kept, StoreDown)
    def run(self, title: Scan.title, folder: Scan.folder, kept_until: Scan.kept_until, content: Scan.content):
        id = yield Scan.id
        kept = yield Together(AddFile(id=id, content=content), AddScan(id=id, title=title, folder=folder, kept_until=kept_until))
        return StoreDown() if kept.refused else Kept(id=id)
