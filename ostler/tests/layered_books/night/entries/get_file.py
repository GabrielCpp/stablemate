from ostler.words import *
from ..values.scan import Scan
from ..core.lend_scan import LendScan, Lent, NoScan
from ..core.store_down import StoreDown

class GetFile(Entry):
    on = call; address = "GET /scans/{id}/file"
    open_to = "everyone"
    takes = {"id": From("path", of=Scan.id)}
    runs = LendScan
    answers = {Lent: Shows(call, status=302, redirect=Lent.address),
               NoScan: Shows(call, status=404, body={"error": Exact("No such scan.")}),
               StoreDown: Shows(call, status=503, body={"error": Exact("Try again.")})}
