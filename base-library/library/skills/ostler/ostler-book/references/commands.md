# A command-line tool

Reached from [../SKILL.md](../SKILL.md) when the service is a program a person types, not a server.
A command is declared like an endpoint and played with the same journeys, cells, input classes, twins,
witness and report.

## Declare a command

```python
class Install(Command):
    does = "Render the selected skills into the repository."
    program = "acme"
    argv = ("install", Flag("--repo", "repo"), Flag("--library", "library"))
    args = Object("InstallArgs", repo=Field(Str(), required=False), library=Field(Str(), required=False))
    answers = (Exit(0, Lines(opaque=("Wired ",)), "files written"), Exit(1, STDERR, "no config"))
    carries = RunInstall
    source = ("acme/cli.py::_run_install",)
```

A step is `Install(InstallArgs(repo="."))`, a fixture whose fields are the `args` names. Leave a flag out by
leaving its field None.

## Cover the whole program

The book covers every command the program's own parser knows, found by reading the entry point and
not the help text alone. A command is complete when a reader could use it without the source:

- **Every argument and flag** is a field of `args`, with its default in `does` when it has one.
- **Every setting the command reads**, from the environment or a configuration file, is named in
  `does` with its default and what it changes.
- **What it reads on stdin, what it prints and which files it writes** are its `stdin`, the shape
  of its answer and a `Files` read in the watch.
- **Every exit** is an `Exit`, and every refusal is a `Rule` with its message word for word.
- **The answer to a flag it does not know** is `refusals = Refusals(unknown_flag=Refusal("<message>", 2))` on the
  command. The run then types such a flag and compares. The program's parser gives this answer before the command does
  anything, so it is never an argument of `args` and never a `Rule` of the model.
- **A cell or a journey compares what it prints.** A line left `opaque` carries a value no run can
  predict, such as a time.

The program itself refuses two calls that belong to no command, the bare call and an unknown command. One
`Command` covers both, because `check` refuses two commands with the same words: `argv = (Positional("word"),)` with `word`
optional, and an action with a rule for each, the bare call first. Every answer it has refuses, so it owes no input
classes.

A whole `run` holds the book to this. It asks each program of the book for its help, from the bare program down, and
prints `exposed: N help pages read`. A command or a flag the help lists and no `Command` declares is named under that
line and fails the run. Declare it, or keep the word as an argument where one `Command` serves them all, as
`argv = ("control", Positional("verb"))`. A command or a flag the program dropped fails its own play. The check reads
only what the program prints, so a setting, a one-letter flag or a command its help hides is found in the source.

A `CommandSurface` plays one environment. An exit only another environment draws, such as a required
setting left unset, is still declared, with `Unseen(Command, "2", Because.RUNTIME, "<why>")` when no
play draws that exit and `Unseen(rule, Because.RUNTIME, "<why>")` for its rule.

## The argv template

A plain string is a word sent as written. The other tokens read an argument by name.

| Token | Sends |
| --- | --- |
| `Flag("--repo", "repo")` | `--repo value` when set. A list repeats the flag once per item. `fmt="dir={}"` shapes the value. |
| `Switch("--force", "force")` | `--force` when the field is true. |
| `Positional("name")` | the value as a word of its own. |
| `stdin = "field"` | that field is sent on stdin and is not in the template. |

Every argument must be read by a token, and every token must name a declared argument, or the class is refused.
A field named `id` typed `Str` is flagged by check; name it `name`.

## Exits

`Exit(code, shape, means)` is one answer. Zero is a success and any other code a refusal.

| Shape | Reads |
| --- | --- |
| `Lines()` | stdout, one string per line. `opaque=(prefix, ...)` leaves out lines that start so. |
| `Columns(Object(...))` | one record per stdout line, its fields in the order declared, split on spaces. The last field takes the rest of the line. Records are compared as a JSON list of them is. |
| `STDERR` | stderr, as the refusal message. |
| an `Object` or `List` | stdout parsed as JSON. |
| `None` | no stdout. |

A refusal's message is stderr for `STDERR`, or the stdout lines joined with a newline for `Lines`. A rule quotes
it word for word with `status=Exited(1)`. stderr of a success is not compared. An exit the declaration does not
list is `Undeclared`, and a stdout off its shape is `OffShape`.

The model answers with `Transaction(*changes, says=(line, ...))`: the changes to the files, and the lines the
command prints. A rule can read `{field}` of the fixture, so a property on the fixture can build a path.

## The sandbox and the watch

`CommandSurface(Seed(files, git=False, name=...), environment)` makes a fresh directory per world from the seed.
Text may name `<sandbox>`, which is the directory. The program runs there with only the environment the book
declares plus `PATH`. No network, no timer, no timeout. The surface writes the sandbox path back as `<sandbox>` in
everything the program printed, so a message built from a path is the same text in every world. Name the
directory (`name="acme"`) when the program reads it.

A `Files` read lists the watched paths: `marks = (Mark("agents.yml", "claude: true"), ...)`. A row is the path and
which of the declared strings the file holds, in the order declared. The model keeps the same rows in a
`Collection`, and `Select`s them. This is how a file the command writes, or must leave alone, is judged. Put the
read in `Service.watch` and give it a column in a matrix.

The model's row is one subclass of `Watched` that names `marks` and `source`. A book never writes its own record
fields, `declared` or `holding`. Make a row with `FileRecord.holding(path, *strings)`. It keeps the strings in
the order the marks list them.

```python
class FileRecord(Watched):
    marks = MARKS
    source = ("acme/outputs.py::write_text",)

row = FileRecord.holding("agents.yml", "claude: true")
```

Something a person does between commands is an `Outside` subclass with `happen(sandbox)` and a carried action.

## A program beside an API

A service whose one program answers HTTP calls and takes commands is one book. Its surface subclasses `CommandsBeside`
in place of `HttpSurface`, and hands it the `CommandSurface` that runs the program:

```python
class DeskSurface(CommandsBeside):
    def __init__(self, environment: Environment):
        super().__init__(Client(environment.address("api")), CommandSurface(Seed(name="desk"), {"DESK_URL": environment.address("api")}))
```

A step that is a `Command` or a `Files` read runs in the sandbox, and any other step is a request. Both read one
set of learned ids. A command that lists the records the API lists carries the same action as the API's read, so
its lines are compared against the model.

- A command that reads through the API declares the host of that read, such as `host="api"`. A flag that gates the
  API's read then gates the command too.
- A program that puts an event the service also hears emits the same `Event` class. Declared twice, it is two events.

## Input classes and twins

They apply to the fields of `args` as to a body. The wire is typed, so the classes `wrong type` and `null` are
not played, and `out of enum` is. A class of `Str(classes={"label": value})` is valid: the model answers it with a
rule. A required field gets `blank` and `missing`. A flag whose absence changes the tool's source of truth, such
as a library found on the machine, is declared optional and always sent, with a decision file saying why.

## Settle behaviour the pages leave out

Read the tool's source for it and state what it does. A why the source or its history gives is a `decisions/*.md`
file citing the file and line. Where the tool's pages and the tool differ,
[which side is true](../SKILL.md#which-side-is-true) settles it.
