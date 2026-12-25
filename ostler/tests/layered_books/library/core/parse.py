import re
from ostler.words import *
from ..values.amount import Amount

class NotAnAmount(Result): text = Amount.text

class Parsed(Result): cents = Amount.cents

@rule((("12.5",), 1250), (("-0.05",), -5), (("1,200",), 120000), (("",), None), (("1.234",), None))
def cents_of(text):
    """An amount in dollars as whole cents. Commas are dropped. None when it is not an amount."""
    found = re.fullmatch(r"(-?)([0-9][0-9,]*)(?:\.([0-9]{1,2}))?", text)
    if not found:
        return None
    sign, whole, part = found.groups()
    cents = int(whole.replace(",", "")) * 100 + int((part or "0").ljust(2, "0"))
    return -cents if sign else cents

class Parse(Core):
    results = (Parsed, NotAnAmount)
    def run(self, text: Amount.text):
        cents = cents_of(text)
        return NotAnAmount(text=text) if cents is None else Parsed(cents=cents)
