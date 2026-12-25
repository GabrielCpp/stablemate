from ostler.words import *
from .api import Api

class ReadTask(Move):
    to = Api; does = "send"; within = "10 seconds"
    takes = {"method": "GET", "path": "/tasks/{id}"}
    gives = {"body": (Api.id, Api.title, Api.done)}
    answers = {200: seen("2026-12-24", "captures/task.json"), 404: seen("2026-12-24", "captures/no-task.json"), None: "refused"}
