from ostler.words import *
from ..values.guest import Guest

class GuestFile(Place):
    at = At(file, "guests.txt", line_end="lf")
    absent = "made"; damaged = "left"; read_by = "the person, in any editor"
    sample = "captures/guests.txt"
    name = Keeps(Guest.name, "one line each")
