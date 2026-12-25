# Example: command

A command is said by its words, its options, what it prints and its exit number.

A person types `generate --size 64 --seed 7` and gets a picture of an island. The same seed must give the same picture in any language, to the last byte.

## The book

`service.py`

```python
from ostler.words import *
from .shared.every_command import EveryCommand
from .entries.generate_command import GenerateCommand
from .entries.anything_else import AnythingElse

class MapsService(Service):
    """Makes a game map from a number, the same map for the same number."""
    entries = (GenerateCommand, AnythingElse)
    shared = (EveryCommand,)
    without = {"start": "each command starts and ends alone",
               "stop": "each command starts and ends alone",
               "settings": "it is the same on every machine",
               "logs": "what a command prints is its answer"}
```

`entries/generate_command.py`

```python
class BadSize(Result): pass

class GenerateCommand(Entry):
    on = command; address = "generate"
    takes = {"size": From("argument", name="--size", of=Island.size, starts=64, wrong=BadSize),
             "seed": From("argument", name="--seed", of=Island.seed, starts=0),
             "out": From("argument", name="--out", of=MapDrawn.file, starts="island.ppm")}
    runs = Generate
    answers = {MapDrawn: Shows(command, out=Exact("{file}"), exit=0),
               NotWritten: Shows(command, err=Exact("Cannot write the picture."), exit=1),
               BadSize: Shows(command, err=Exact("--size is 8 to 256."), exit=2)}
```

`entries/anything_else.py`

```python
class AnythingElse(Entry):
    """No word, another word, or an option not listed above."""
    on = command; address = "anything else"
    gives = Shows(command, err=Exact("usage: islands generate [--size N] [--seed N] [--out FILE]"), exit=2)
```

`shared/every_command.py`

```python
class EveryCommand(Around):
    """How the options of each command are read."""
    entries = "all"; on = command
    again = "last"
    options = Options(unknown="anything else", equals="read")
```

`core/generate.py`

```python
class MapDrawn(Result): file = Field(str)

class NotWritten(Result): pass

@rule((([0.9, 0.1, 0.9, 0.1], 2), ("~#", "~#")), (([0.5, 0.49, 0.0, 1.0], 2), ("~#", "#~")))
def coast(draws, size: Island.size):
    """Water where the draw is 0.5 or more and land below it, row by row from the top left."""
    cells = ["~" if d >= 0.5 else "#" for d in draws[:size * size]]
    return tuple("".join(cells[i:i + size]) for i in range(0, len(cells), size))

@rule(((("~#",),), b"P6 2 1 255\n\x1e\x3c\x78\x50\x8c\x3c"))
def picture(rows):
    """A P6 picture: the head as text, then three bytes a cell."""
    width = len(rows[0]) if rows else 0
    body = b"".join(bytes((0x1E, 0x3C, 0x78) if c == "~" else (0x50, 0x8C, 0x3C)) for r in rows for c in r)
    return f"P6 {width} {len(rows)} 255\n".encode("ascii") + body

class Generate(Core):
    results = (MapDrawn, NotWritten)
    def run(self, size: Island.size, seed: Island.seed, out: MapDrawn.file):
        rows = coast(Seeded(seed, by="MT19937, 53 bits a number", most=65536), size)
        done = yield WritePicture(out=out, content=picture(rows))
        return NotWritten() if done.refused else MapDrawn(file=out)
```

`places/out_file.py`

```python
class OutFile(Place):
    at = At(file, "{out}")
    read_by = "the person who ran the command"
    absent = "made"; damaged = "replaced"
    sample = "captures/island.ppm"
```

`places/write_picture.py`

```python
class WritePicture(Move):
    to = OutFile; does = "write"; within = "10 seconds"
    takes = {"content": bytes}
    answers = {"written": seen("2026-12-24", "captures/island.ppm"), None: "refused"}
```

`values/island.py`

```python
class Island(Record):
    size = Field(int, least=8, most=256)
    seed = Field(int)
    rows = Field([str])
```

## What to notice

- **Each option has its name, its start value and its wrong answer.** `BadSize` prints one line and exits with 2.
- **Chance is a list of draws.** `Seeded` names the generator and how a draw becomes a number. The rule `coast` takes the draws, so its examples hold in any language.
- **A binary file is a rule that ends in bytes.** `picture` has an example with every byte.
- **The path is typed by the person.** `At(file, "{out}")` takes it from the option `--out`.
- **Two streams.** `out` is what a script reads, and `err` is what a person reads when it fails.
