from ostler.words import *

class OutFile(Place):
    at = At(file, "{out}")
    read_by = "the person who ran the command"
    absent = "made"; damaged = "replaced"
    sample = "captures/island.ppm"
