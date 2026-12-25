# Example: library

A library is said by its public functions: what each takes, gives and raises.

Another programmer calls the function. They never see a page, and an amount that is wrong by a cent is their customer's cent.

## The book

`service.py`

```python
from ostler.words import *
from .entries.parse_amount import ParseAmount

class LibraryService(Service):
    """Functions that another program calls."""
    entries = (ParseAmount,)
    without = {"start": "the program that calls it starts it",
               "stop": "the program that calls it stops it",
               "settings": "it takes all it needs from its caller",
               "logs": "it answers its caller and prints nothing"}
```

`entries/parse_amount.py`

```python
class ParseAmount(Entry):
    """The one public function."""
    on = library; address = "money.parse_amount(text)"
    takes = {"text": From("argument", of=Amount.text)}
    runs = Parse
    answers = {Parsed: Shows(library, returns=Amount.cents), NotAnAmount: Shows(library, error="NotAnAmount", raises=Exact("'{text}' is not an amount"))}
```

`core/parse.py`

```python
import re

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
```

`values/amount.py`

```python
class Amount(Record):
    text = Field(str)
    cents = Field(int)
```

## What to notice

- **The address is the function and its inputs.** It is written as callers write it, with what they import it from. A new app in another language keeps the words and gives them the form of that language, such as `parseAmount`.
- **A wrong amount raises.** `error` is the name a caller catches. The message is exact, because a caller prints it.
- **The rule holds the whole decision.** Its examples cover a sign, a comma, one decimal, three decimals and nothing.
