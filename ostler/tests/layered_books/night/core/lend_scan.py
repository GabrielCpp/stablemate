from ostler.words import *
from ..values.scan import Scan
from ..places.lend_file import LendFile
from .store_down import StoreDown

class Lent(Result): address = Field(str)

class NoScan(Result): pass

class LendScan(Core):
    results = (Lent, NoScan, StoreDown)
    def run(self, id: Scan.id):
        lent = yield LendFile(id=id)
        if lent.refused:
            return StoreDown()
        return NoScan() if lent.answer == "nothing" else Lent(address=lent.address)
