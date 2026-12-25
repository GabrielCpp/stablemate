from ostler.words import *
from ..core.done import Done
from ..core.save_draft import SaveDraft

port = Setting(int, sources=("--port", "ACME_PORT", "acme.toml"), starts=8080)

class Listens(Entry):
    """The server starts."""
    on = machine; address = "starts"; runs = SaveDraft
    answers = {Done: Shows(machine, listens=port)}
