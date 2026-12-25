from ostler.words import *
from .items import Items

class AddItem(Move):
    to = Items; does = "add"; within = "5 seconds"
    changes = (Items.id, Items.name, Items.folded, Items.bought)
    answers = {"added": ours, "taken": ours, None: "refused"}
