from ostler.words import *
from .entries.before_tool import BeforeTool
from .entries.anything_else import AnythingElse

class AgentService(Service):
    """Asks a model whether a command is safe to run, and stops the ones that are not."""
    entries = (BeforeTool, AnythingElse)
