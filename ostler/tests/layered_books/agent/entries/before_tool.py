from ostler.words import *
from ..values.call import Call
from ..core.judge import Judge, LetGo, NotAsked, Refused

class NotJson(Result): pass

class BeforeTool(Entry):
    """The agent starts it before each tool, and hands it one JSON object on standard input."""
    on = command; address = "guard"
    takes = {"tool": From("input", name="tool_name", of=Call.tool, wrong=NotJson),
             "command": From("input", name="tool_input.command", of=Call.command, starts="")}
    runs = Judge
    answers = {LetGo: Shows(command, exit=0),
               NotAsked: Shows(command, err=Exact("guard: no answer, going on"), exit=0),
               NotJson: Shows(command, err=Exact("guard: input is not a tool call"), exit=1),
               Refused: Shows(command, err=Exact("{why}"), exit=2)}
