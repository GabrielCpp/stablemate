from ostler.words import *
from ..values.item import Item
from ..rules.item_id import item_id
from ..core.back_item import Returned, BackItem
from ..core.no_item import NoItem
from ..core.store_failed import StoreFailed
from ..core.usage import Usage

class BackCommand(Entry):
    on = command; address = "back ID"
    takes = {"number": From("argument", name="ID", of=Item.id, check=item_id, missing=Usage, wrong=NoItem)}
    runs = BackItem
    answers = {Returned: Shows(command, out=Exact("{title} is back"), exit=0),
               NoItem: Shows(command, err=Exact("No item {number}."), exit=1),
               Usage: Shows(command, err=Exact("usage: lender add TITLE | lend ID PERSON [--days N] | back ID | list [--out]"), exit=2),
               StoreFailed: Shows(command, err=Exact("The list cannot be opened."), exit=1)}
