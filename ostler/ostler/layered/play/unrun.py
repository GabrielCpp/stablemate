"""The code of the app that no step of a play ran, out of what the app's own coverage tool printed."""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from itertools import groupby

GO = re.compile(r"(.+):(\d+)\.\d+,(\d+)\.\d+ \d+ (\d+)")


def lines_run(text: str) -> dict[str, dict[int, bool]]:
    """Whether each line was run, by file, from lcov or from a Go cover profile. A line that one block ran is run."""
    out: dict[str, dict[int, bool]] = {}
    file = ""
    for line in text.splitlines():
        if line.startswith("SF:"):
            file = line[3:].strip()
        elif line.startswith("DA:"):
            number, hits = line[3:].split(",")[:2]
            out.setdefault(file, {})[int(number)] = hits.strip() != "0" or out.get(file, {}).get(int(number), False)
        elif found := GO.fullmatch(line.strip()):
            block = out.setdefault(found[1], {})
            for number in range(int(found[2]), int(found[3]) + 1):
                block[number] = found[4] != "0" or block.get(number, False)
    return out


def own(path: str, files: list[str]) -> str:
    """The file of the checkout that a path inside a container, a Go package or one folder of the app means."""
    ends = [file for file in files if path == file or path.endswith(f"/{file}")]
    if not ends:
        inside = [file for file in files if file.endswith(f"/{path}")]
        return inside[0] if len(inside) == 1 else ""
    return max(ends, key=len)


def unrun(text: str, files: Iterable[str]) -> dict[str, str]:
    """The lines of each file that nothing ran, and each file the tool says nothing of."""
    files = list(files)
    seen: dict[str, dict[int, bool]] = {}
    for path, lines in lines_run(text).items():
        if at := own(path, files):
            known = seen.setdefault(at, {})
            known.update({number: ran or known.get(number, False) for number, ran in lines.items()})
    told = {file: spans(number for number, ran in seen[file].items() if not ran) if file in seen else "no line known" for file in files}
    return {file: said for file, said in sorted(told.items()) if said}


def spans(numbers: Iterable[int]) -> str:
    """Numbers as ranges, as in `3-5, 9`."""
    runs = [[number for _, number in group] for _, group in groupby(enumerate(sorted(numbers)), key=lambda one: one[1] - one[0])]
    return ", ".join(str(run[0]) if len(run) == 1 else f"{run[0]}-{run[-1]}" for run in runs)


def listing(left: Mapping[str, str]) -> str:
    return "".join(f"{file}: {said}\n" for file, said in left.items())
