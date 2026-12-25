from ostler.words import *
from .worker import Worker

class Ping(Move):
    to = Worker; does = "run"; takes = {"arguments": ("ping",)}
    within = "1 second"
    answers = {0: seen("2026-12-01", "captures/ping.txt"), None: "refused"}
