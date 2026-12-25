from ostler.words import *
from ..values.task import Task

tasks_address = Setting(str, sources=("build",), starts="https://tasks.example.com")

class Api(Place):
    at = At(call, tasks_address, product="the tasks service")
    signed_by = "nobody"
    sample = "captures/task.json"
    id = Keeps(Task.id, "id", unique=True)
    title = Keeps(Task.title, "title")
    done = Keeps(Task.done, "done")
