from ostler.words import *
from ..values.task import Task
from ..places.put_reminder import PutReminder

class Reminded(Result): pass

class NotReminded(Result): pass

class Remind(Core):
    results = (Reminded, NotReminded)
    def run(self, id: Task.id, title: Task.title):
        put = yield PutReminder(id=id, text=title)
        return NotReminded() if put.refused else Reminded()
