from ostler.words import *
from ..values.item import Item
from ..rules.item_id import item_id
from ..values.loan import Loan
from ..core.lend_item import AlreadyWith, Lent, LendItem
from ..core.no_item import NoItem
from ..core.store_failed import StoreFailed
from ..core.usage import Usage

class LendCommand(Entry):
    on = command; address = "lend ID PERSON"
    takes = {"number": From("argument", name="ID", of=Item.id, check=item_id, missing=Usage, wrong=NoItem),
             "person": From("argument", name="PERSON", of=Item.person, wrong=Usage),
             "days": From("argument", name="--days", of=Loan.days, starts=14, wrong=Usage)}
    runs = LendItem
    answers = {Lent: Shows(command, out=Exact("{title} is with {person} until {due}"), exit=0),
               NoItem: Shows(command, err=Exact("No item {number}."), exit=1),
               AlreadyWith: Shows(command, err=Exact("{title} is already with {person}."), exit=3),
               Usage: Shows(command, err=Exact("usage: lender add TITLE | lend ID PERSON [--days N] | back ID | list [--out]"), exit=2),
               StoreFailed: Shows(command, err=Exact("The list cannot be opened."), exit=1)}
