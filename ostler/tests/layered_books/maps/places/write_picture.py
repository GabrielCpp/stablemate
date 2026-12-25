from ostler.words import *
from .out_file import OutFile

class WritePicture(Move):
    to = OutFile; does = "write"; within = "10 seconds"
    takes = {"content": bytes}
    answers = {"written": seen("2026-12-24", "captures/island.ppm"), None: "refused"}
