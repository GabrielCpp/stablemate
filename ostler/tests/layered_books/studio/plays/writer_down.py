from ostler.words import *
from ..places.writer import Writer
from ..entries.add_by_command import AddByCommand

@rule(((1,), {"title": "Picture 1", "content": "a-boat.jpg"}), ((40,), {"title": "Picture 40", "content": "a-boat.jpg"}))
def nth_picture(n):
    return {"title": f"Picture {n}", "content": "a-boat.jpg"}

writer_down = World(fill={AddByCommand: (40, nth_picture)}, place={Writer: None}, machine="language fr")
