from ostler.words import *
from ..values.item import Item
from ..values.loan import Loan
from ..values.today import Today
from ..rules.due_day import due_day
from ..places.find_row import FindRow
from ..places.change_row import ChangeRow
from .no_item import NoItem
from .store_failed import StoreFailed

class Lent(Result):
    title = Item.title
    person = Item.person
    due = Item.due

class AlreadyWith(Result):
    title = Item.title
    person = Item.person

class LendItem(Core):
    results = (Lent, NoItem, AlreadyWith, StoreFailed)
    def run(self, number: Item.id, person: Item.person, days: Loan.days):
        found = yield FindRow(id=number)
        if found.refused:
            return StoreFailed()
        if found.answer == "nothing":
            return NoItem(number=number)
        if found.person:
            return AlreadyWith(title=found.title, person=found.person)
        today = yield Today.day
        due = due_day(today, days)
        changed = yield ChangeRow(id=number, person=person, due=due)
        return StoreFailed() if changed.refused else Lent(title=found.title, person=person, due=due)
