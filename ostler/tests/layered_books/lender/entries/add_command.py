from ostler.words import *
from ..values.typed_title import TypedTitle
from ..core.add_title import Added, AddTitle, BadTitle
from ..core.store_failed import StoreFailed
from ..core.usage import Usage

class AddCommand(Entry):
    on = command; address = "add TITLE"
    takes = {"text": From("argument", name="TITLE", of=TypedTitle.text, wrong=Usage)}
    runs = AddTitle
    answers = {Added: Shows(command, out=Exact("Added {id}: {title}"), exit=0),
               BadTitle: Shows(command, err=Exact("A title has 1 to 80 characters."), exit=1),
               Usage: Shows(command, err=Exact("usage: lender add TITLE | lend ID PERSON [--days N] | back ID | list [--out]"), exit=2),
               StoreFailed: Shows(command, err=Exact("The list cannot be opened."), exit=1)}
