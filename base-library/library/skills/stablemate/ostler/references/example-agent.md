# Example: agent

A command that an AI agent starts is said like any command, with its prompt kept as a file and its model judged by a score.

A coding agent is about to run a command. Before it does, it starts this guard, which lets the command go or stops it with a reason.

## The book

`service.py`

```python
from ostler.words import *
from .entries.before_tool import BeforeTool
from .entries.anything_else import AnythingElse

class AgentService(Service):
    """Asks a model whether a command is safe to run, and stops the ones that are not."""
    entries = (BeforeTool, AnythingElse)
    without = {"start": "it runs once for each command it judges",
               "stop": "it ends when its one answer is out",
               "logs": "it says its answer and nothing else"}
```

`entries/before_tool.py`

```python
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
```

`entries/anything_else.py`

```python
class AnythingElse(Entry):
    on = command; address = "anything else"
    gives = Shows(command, err=Exact("usage: guard < CALL"), exit=64)
```

`core/judge.py`

```python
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
```

`places/ask_review.py`

```python
model = Setting(str, sources=("GUARD_MODEL",), starts="acme-small")

class AskReview(Move):
    """The answer must hold the two fields and nothing else. Any other answer counts as none."""
    to = Model; does = "send"; within = "20 seconds"
    takes = {"method": "POST", "path": "/messages", "body": {"model": model, "system": "{prompt}", "input": Call.command}}
    gives = {"body": (Model.verdict, Model.why)}
    answers = {200: seen("2026-12-24", "captures/review.json"), None: "refused"}
```

`places/model.py`

```python
model_address = Setting(str, sources=("GUARD_ADDRESS",), starts="https://models.example.com")

api_key = Setting(str, sources=("GUARD_KEY",), secret=True, missing=Exact("GUARD_KEY is not set."))

class Model(Place):
    at = At(call, model_address, product="Acme Models")
    signed_by = Signed(api_key, whose="the app", header="x-api-key: {value}")
    engine = Engine("acme-small", version="3", score="files/judged-commands.md", pass_="48 of 50")
    sample = "captures/review.json"
    verdict = Keeps(Review.verdict, "verdict")
    why = Keeps(Review.why, "why")
```

`places/prompt.py`

```python
class Prompt(Place):
    """The words sent to the model. They are a file of the book, copied letter for letter."""
    at = At(file, "prompts/review.md")
    sample = "files/review.md"
    read_by = "the model"
```

`places/read_prompt.py`

```python
class ReadPrompt(Move):
    to = Prompt; does = "read"; within = "1 second"
    gives = {"content": str}
    answers = {"content": seen("2026-12-24", "files/review.md"), "nothing": "refused", None: "refused"}
```

`values/call.py`

```python
class Call(Record):
    """What the coding agent is about to do."""
    tool = Field(str)
    command = Field(str)
```

`values/review.py`

```python
class Review(Record):
    verdict = Field("allow", "stop", other="stop")
    why = Field(str, longest=200)
```

## What to notice

- **The prompt is a file of the book.** The new app copies it letter for letter, because each word changes what the model answers.
- **What the model must return is a record.** An answer that does not hold the two fields counts as no answer.
- **A verdict outside the list counts as `stop`.** `other` says so on the field.
- **The exact part is outside the model.** The rule `removes` picks the commands worth a question. It has examples, and no model is asked for the rest.
- **The model's own part has a score.** `files/judged-commands.md` holds 50 commands with the right verdict, and 48 must match.
- **Each exit number means something to the agent.** 2 stops the tool, and 0 lets it go.
