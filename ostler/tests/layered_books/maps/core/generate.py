from ostler.words import *
from ..values.island import Island
from ..places.write_picture import WritePicture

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
