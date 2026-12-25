from ostler.words import *
from ..values.task import Task
from .phone import Phone

class PutReminder(Move):
    """It comes an hour after the move, also with the app closed. A press on it opens the task."""
    to = Phone; does = "notify"; within = "5 seconds"
    takes = {"id": Task.id, "title": Exact("Still to do"), "text": Task.title, "goes": Leads("acme://tasks/{id}", with_={"id": Task.id}), "after": "1 hour"}
    answers = {"shown": seen("2026-12-24", "captures/reminder.png"), None: "refused"}
