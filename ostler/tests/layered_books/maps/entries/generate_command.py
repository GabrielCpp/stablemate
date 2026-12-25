from ostler.words import *
from ..values.island import Island
from ..core.generate import Generate, MapDrawn, NotWritten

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
