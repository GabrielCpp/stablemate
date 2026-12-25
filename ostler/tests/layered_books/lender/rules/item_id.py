from ostler.words import *

@rule((("7",), 7), (("07",), None), (("x",), None), (("",), None))
def item_id(number):
    """The id the number names when it is written in plain digits as the list shows them, else nothing."""
    return int(number) if number.isascii() and number.isdigit() and str(int(number)) == number else None
