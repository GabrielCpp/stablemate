from ostler.words import *
from ..values.task import Task
from ..places.keep_task import KeepTask
from ..places.read_kept import ReadKept
from ..places.read_task import ReadTask

class Fresh(Result): title = Task.title; done = Task.done

class Old(Result): title = Task.title; done = Task.done

class Gone(Result): pass

class NoNetwork(Result): pass

class OpenTask(Core):
    results = (Fresh, Old, Gone, NoNetwork)
    def run(self, id: Task.id):
        got = yield ReadTask(id=id)
        if got.answer == 404:
            return Gone()
        if got.refused:
            kept = yield ReadKept(id=id)
            return Old(title=kept.title, done=kept.done) if kept.answer == "one" else NoNetwork()
        yield KeepTask(id=id, title=got.title, done=got.done)
        return Fresh(title=got.title, done=got.done)
