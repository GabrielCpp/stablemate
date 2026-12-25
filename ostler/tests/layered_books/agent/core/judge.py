from ostler.words import *
from ..values.call import Call
from ..values.review import Review
from ..places.ask_review import AskReview
from ..places.read_prompt import ReadPrompt

@rule((("git status",), False), (("rm -rf build",), True), (("ls; rm a",), True), (("firm up",), False), (("",), False))
def removes(command):
    """The word rm stands in it."""
    return "rm" in command.replace(";", " ").split()

class LetGo(Result): pass

class Refused(Result): why = Review.why

class NotAsked(Result): pass

class Judge(Core):
    """Only a command that removes something is worth a question. With no answer the agent goes on."""
    results = (LetGo, Refused, NotAsked)
    def run(self, tool: Call.tool, command: Call.command):
        if tool != "Bash" or not removes(command):
            return LetGo()
        prompt = yield ReadPrompt()
        if prompt.refused:
            return NotAsked()
        said = yield AskReview(prompt=prompt.content, input=command)
        if said.refused:
            return NotAsked()
        return LetGo() if said.verdict == "allow" else Refused(why=said.why)
