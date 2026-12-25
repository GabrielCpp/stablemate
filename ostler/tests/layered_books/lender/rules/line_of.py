from ostler.words import *

@rule(((1, "Ladder", None, None), "1  Ladder"), ((2, "Kettle", "Ana", "2027-01-08"), "2  Kettle  Ana, 2027-01-08"))
def line_of(id, title, person, due):
    """One line of the list: the id, two spaces and the title, then for an item on loan two spaces, the person, a comma and the day it is due."""
    text = f"{id}  {title}"
    return text + (f"  {person}, {due}" if person else "")
