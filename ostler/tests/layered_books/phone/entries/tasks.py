from ostler.words import *

class Tasks(Screen):
    """The first screen. Back leaves the app from here."""
    address = "tasks"
    open_to = "everyone"
    layout = Column(Heading("Tasks"), Text("Open a task from its link."))
