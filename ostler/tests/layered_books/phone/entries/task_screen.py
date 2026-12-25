from ostler.words import *
from ..values.task import Task
from ..core.ask_once import Allowed, AskOnce, NotAllowed
from ..core.open_task import Fresh, Gone, NoNetwork, Old, OpenTask
from ..core.remind import NotReminded, Remind, Reminded
from .tasks import Tasks

class TaskScreen(Screen):
    """One task, from the server or from the phone."""
    address = "tasks/{id}"
    open_to = "everyone"
    takes = {"id": From("path", of=Task.id)}
    says_nothing_on = (Reminded, NotReminded)
    reminding = Runs(Remind, overlap="first", with_={"title": Task.title})
    task = Loads(OpenTask, again=("returns", "online"), overlap="newest")
    asking = Runs(AskOnce, overlap="first")
    title = Heading(Task.title, wraps="cut")
    old = Note(Exact("Shown as it was last seen."), name="old")
    gone = Note(Exact("This task was deleted."), name="gone")
    lost = Alert(Exact("No network."), name="lost")
    remind = Button(Exact("Remind me"), height="48dp")
    told = Status(name="told")
    layout = Column(ByKind(task, {Fresh: Column(title, remind, told), Old: Column(old, title), Gone: gone, NoNetwork: lost}))
    acts = (Act(remind, "press", does=asking, on={Allowed: (Sets(told, Exact("You will be reminded.")), reminding), NotAllowed: Sets(told, Exact("Turn on notifications in the phone's settings."))}),
            Act(page, "back", does=Goes(Tasks, history="replace")))
