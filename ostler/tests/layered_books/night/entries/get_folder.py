from ostler.words import *
from ..values.page_of import PageOf
from ..values.scan import Scan
from ..core.show_folder import OnePage, ShowFolder
from ..core.store_down import StoreDown

class GetFolder(Entry):
    """A caller asks again with `after` set to the last id it got. A page with fewer than twenty is the last."""
    on = call; address = "GET /folders/{folder}/scans"
    open_to = "everyone"
    takes = {"folder": From("path", of=Scan.folder), "after": From("query", of=PageOf.after, starts="")}
    runs = ShowFolder
    answers = {OnePage: Shows(call, status=200, body={"scans": [{"id": Scan.id, "title": Scan.title}]}),
               StoreDown: (Shows(call, status=503, body={"error": Exact("Try again.")}), Shows(command, err=Exact("the table does not answer")))}
