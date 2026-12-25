# Formula

A formula is how the book works out a value the app calculates, for any input.

An estimator reads a total on a bill. A book that says "a number" lets a rebuilt app print a wrong one, and three examples let it be wrong on the fourth. So the writer gives the rule itself, rounding included, and the play works the number out and compares. A bill, a printed file and a command that show the same total all name the same formula.

## Feature

```python
@rule(((Decimal("1.005"),), Decimal("1.01")))
def cents(amount: Decimal) -> Decimal:
    """A half goes up."""
    return amount.quantize(Decimal("0.01"), ROUND_HALF_UP)

@rule((([Line(quantity=3, price=Decimal("0.335"))], Decimal("0.15")), Decimal("1.16")))
def bill_total(lines: list[Line], tax: Decimal) -> Decimal:
    """What a customer pays: each line rounded to the cent first, then the tax on their sum."""
    sum_of_lines = sum(cents(line.quantity * line.price) for line in lines)
    return cents(sum_of_lines * (1 + tax))

class Bill(Record):
    subtotal = Field(Decimal)
    total = Field(Decimal, by=bill_total)
```

## Contract

### `@rule(*examples)`

Marks a function that gives a value from other values of the book, and from nothing else.

For the writer.

Each example is `((inputs), result)`. The function returns the value the app must show. The play works it out for each step, a rebuild trial tries it on inputs nobody listed, and the builder reads it as the rule. A rule may import `re`, `math`, `struct`, `json`, `base64`, `hashlib`, `datetime`, `decimal`, `zoneinfo`, `unicodedata` and `urllib.parse`, inside the function. A time thirty days before another is worked out this way from the time the rule is given, as `thirty_days_before` does in [Live](example-live.md#the-book).

#### Failure modes

- When it reads the clock, a file or the network: `check` refuses.
- When the app shows another value: the play reports a `Wrong` with the inputs, the book's value and the app's.

### `Field(..., by=RULE)`

Says a field's value comes from a rule. A number the app works out with no rule is a gap.

## The same rule in another language

The notation is the book's, not the app's, and its meaning is fixed here. It is Python's, to the last edge: how it rounds, how many digits a decimal keeps, how it orders text. A division by zero gives no value, so the check refuses a rule that can reach one. It may use a short list of libraries only, and [reading](reading.md) gives that list beside the meanings other languages change. Python's own `round` sends a half to the even number, and many languages send it up. A builder who copies the words can get another column or another cent. The check therefore runs each rule on inputs it draws itself: halves, empty text, rare spaces, the largest value. It keeps each input with its result in a file beside the rule. A builder in any language runs that file against their own code.

## When the rule cannot be written

A value that comes from a trained model, a vendor or a very large table has no short rule. The writer keeps the model or the table as a file of the book and names it. When it belongs to a vendor, the field says so, and the verdict lists it as unproven.
