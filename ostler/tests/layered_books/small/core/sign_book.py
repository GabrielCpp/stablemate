from ostler.words import *
from ..values.guest import Guest
from ..places.add_line import AddLine

class Welcomed(Result): name = Guest.name

class NotKept(Result): pass

class SignBook(Core):
    results = (Welcomed, NotKept)
    def run(self, name: Guest.name):
        added = yield AddLine(name=name)
        return NotKept() if added.refused else Welcomed(name=name)
