from ostler.words import *
from ..values.amount import Amount
from ..core.parse import NotAnAmount, Parse, Parsed

class ParseAmount(Entry):
    """The one public function."""
    on = library; address = "money.parse_amount(text)"
    takes = {"text": From("argument", of=Amount.text)}
    runs = Parse
    answers = {Parsed: Shows(library, returns=Amount.cents), NotAnAmount: Shows(library, error="NotAnAmount", raises=Exact("'{text}' is not an amount"))}
