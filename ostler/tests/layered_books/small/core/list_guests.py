from ostler.words import *
from ..values.guest import Guest
from ..places.read_lines import ReadLines

class AllGuests(Result): guests = [Guest]

class NoneYet(Result): pass

class CannotRead(Result): pass

class ListGuests(Core):
    results = (AllGuests, NoneYet, CannotRead)
    def run(self):
        read = yield ReadLines()
        if read.refused:
            return CannotRead()
        return NoneYet() if read.answer == "nothing" else AllGuests(guests=read.rows)
