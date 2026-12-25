from __future__ import annotations

import ast
import functools
import importlib
import importlib.machinery
import importlib.util
import pathlib
import re
import sys
from collections.abc import Iterator
from typing import Any

from ostler import words

FOLDERS = {
    "values": "records and settings",
    "rules": "rules",
    "places": "places and moves",
    "core": "cores and their Results",
    "entries": "every way in",
    "shared": "what entries share",
    "plays": "the states a play starts from",
}
MAY = {
    "values": {"values", "rules"},
    "rules": {"values", "rules"},
    "places": {"values", "rules", "places"},
    "core": {"values", "rules", "places", "core"},
}
HOME = (
    (words.Entry, "entries"),
    (words.Core, "core"),
    (words.Result, "core"),
    (words.Place, "places"),
    (words.Move, "places"),
    (words.Record, "values"),
    (words.Around, "shared"),
)
ALONE = (words.Entry, words.Core, words.Place, words.Move, words.Record, words.Around)


def snake(n):
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", n).lower()


def files(path):
    return sorted(
        f for f in pathlib.Path(path).rglob("*.py") if "__pycache__" not in f.parts and f.name != "__init__.py"
    )


def is_book(path):
    return (pathlib.Path(path) / "service.py").exists()


def modules(path):
    """Imports each file of a book as a fresh package, by its path in the book."""
    path = pathlib.Path(path).resolve()
    top = "book_" + re.sub(r"\W", "_", path.name)
    for module in [loaded for loaded in sys.modules if loaded == top or loaded.startswith(top + ".")]:
        del sys.modules[module]
    spec = importlib.machinery.ModuleSpec(top, None, is_package=True)
    spec.submodule_search_locations = [str(path)]
    sys.modules[top] = importlib.util.module_from_spec(spec)
    if not is_book(path):
        raise words.Refused(f"{path.name} has no service.py. That file imports every entry, and a book opens there")
    importlib.invalidate_caches()
    out = {}
    for file in files(path):
        at = file.relative_to(path)
        if at.parts[0] not in FOLDERS and at != pathlib.Path("service.py"):
            raise words.Refused(f"{at} stands in no folder of a book. Those are {', '.join(FOLDERS)}")
        out[at.as_posix()] = importlib.import_module(top + "." + ".".join(at.with_suffix("").parts))
    return out


@functools.lru_cache(maxsize=None)
def tree(text: str) -> ast.Module:
    """A file of the book, parsed once however many looks read it. No look may change it."""
    return ast.parse(text)


LONGEST_SAMPLES = 3000
LONGEST_FILE = 400


def long_samples(texts: dict[str, str]) -> Iterator[str]:
    """The rules whose examples are too long for a person to read."""
    for at, text in texts.items():
        for node in tree(text).body:
            if not (isinstance(node, ast.FunctionDef) and node.decorator_list):
                continue
            size = sum(len(ast.get_source_segment(text, one) or "") for one in node.decorator_list)
            if size > LONGEST_SAMPLES:
                yield f"{at} gives {node.name} examples of {size} letters, and {LONGEST_SAMPLES} is the most. Cut each to the smallest sample that shows its case, and give a sample that rules share its own file in rules/"


def long_files(texts: dict[str, str]) -> Iterator[str]:
    """The files too long for a person to read. `service.py` grows with the entries it lists."""
    for at, text in texts.items():
        lines = len(text.splitlines())
        if lines > LONGEST_FILE and at != "service.py":
            yield f"{at} has {lines} lines, and {LONGEST_FILE} is the most. Give each part of the page, or each step of the core, a file of its own, with the name a person would call it"


def own(text):
    """The names a file defines at its top level."""
    for node in tree(text).body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
            yield node.name, node
        elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            yield node.targets[0].id, node


def rank(at):
    return (list(FOLDERS).index(at.split("/")[0]) if "/" in at else 9, at)


def load(path):
    ns = {name: getattr(words, name) for name in words.__all__}
    came = {}
    found = modules(path)
    root = pathlib.Path(path)
    listed = [
        snake(entry.__name__)
        for service in vars(found["service.py"]).values()
        if isinstance(service, type) and issubclass(service, words.Service)
        for entry in service.entries
    ]

    def order(at):
        stem = pathlib.Path(at).stem
        return (rank(at)[0], listed.index(stem) if at.startswith("entries/") and stem in listed else 0, at)

    for at in sorted(found, key=order):
        for name, _ in own((root / at).read_text()):
            if name in came:
                raise words.Refused(f"{name} stands in {came[name]} and in {at}. A name stands once in a book")
            came[name] = at
            ns[name] = getattr(found[at], name)
    ns["__files__"] = came
    join_parts(ns, came, {f.relative_to(root).as_posix(): f.read_text() for f in files(root)})
    return ns


def home(value):
    """The folder an item belongs in, or None for one that files share."""
    if isinstance(value, words.World):
        return "plays"
    if isinstance(value, (words.Setting, words.Texts)):
        return "values"
    if "examples" in getattr(value, "__dict__", {}):
        return "rules"
    return next((f for base, f in HOME if isinstance(value, type) and issubclass(value, base)), None)


def check(path, ns):
    """What stands in the wrong file or folder, is listed nowhere, or is used by nothing."""
    root = pathlib.Path(path)
    came = ns["__files__"]
    texts = {f.relative_to(root).as_posix(): f.read_text() for f in files(root)}
    asked = takers(texts)
    service = [v for n, v in ns.items() if came.get(n) == "service.py"]
    if len(service) != 1 or not (isinstance(service[0], type) and issubclass(service[0], words.Service)):
        yield "service.py holds one Service and nothing else"
        return
    yield from forbidden_imports(texts)
    yield from misplaced_files(ns, came, texts, asked)
    yield from unlisted(ns, came, service[0])
    yield from long_samples(texts)
    yield from long_files(texts)
    yield from unused_files(came, texts, asked)


def takers(texts: dict[str, str]) -> dict[tuple[str, str], set[str]]:
    """Who takes each name from each file."""
    asked: dict[tuple[str, str], set[str]] = {}
    for at, text in texts.items():
        for node in ast.walk(tree(text)):
            if isinstance(node, ast.ImportFrom) and node.level:
                for alias in node.names:
                    asked.setdefault((imported_file(at, node), alias.name), set()).add(at)
    return asked


def one_taker(at: str, asked: dict[tuple[str, str], set[str]]) -> str | None:
    """The one file that takes from a shared file, or nothing when several do."""
    by = {who for (there, _), who_takes in asked.items() if there == at for who in who_takes}
    return by.pop() if at.startswith("shared/") and len(by) == 1 else None


def join_parts(ns: dict[str, Any], came: dict[str, str], texts: dict[str, str]) -> None:
    """Gives a page what its parts declare in their own files, as if it stood on the page."""
    asked = takers(texts)
    pages = {came[n]: v for n, v in ns.items() if n in came and isinstance(v, type) and issubclass(v, (words.Screen, words.Around))}
    for name, at in came.items():
        user = at if at in pages else one_taker(at, asked)
        while user and user not in pages:
            user = one_taker(user, asked)
        if user and not callable(ns[name]) and not hasattr(pages[user], name):
            setattr(pages[user], name, ns[name])


def imported_file(at: str, node: ast.ImportFrom) -> str:
    base = pathlib.Path(at).parent
    for _ in range(node.level - 1):
        base = base.parent
    return base.joinpath(*(node.module or "").split(".")).as_posix() + ".py"


def forbidden_imports(texts: dict[str, str]) -> Iterator[str]:
    """The imports a folder may not make."""
    for at, text in texts.items():
        for node in ast.walk(tree(text)):
            if not (isinstance(node, ast.ImportFrom) and node.level):
                continue
            there = imported_file(at, node)
            source, target = at.split("/")[0], there.split("/")[0]
            if source in MAY and target not in MAY[source]:
                yield f"{at} takes {node.names[0].name} from {target}/. What stands in {source}/ knows only {', '.join(sorted(MAY[source]))}"


def misplaced_files(
    ns: dict[str, Any], came: dict[str, str], texts: dict[str, str], asked: dict[tuple[str, str], set[str]]
) -> Iterator[str]:
    for at in texts:
        if at == "service.py":
            continue
        here = [n for n, a in came.items() if a == at]
        stem = pathlib.Path(at).stem
        chief = next((n for n in here if snake(n) == stem), None)
        if chief is None:
            yield f"{at} holds {', '.join(here) or 'nothing'}. A file is named after its one item, such as {snake(here[0]) if here else 'post_note'}.py"
            continue
        yield from wrong_folder(at, chief, ns[chief])
        yield from extra_items(ns, at, chief, here, asked)


def wrong_folder(at: str, chief: str, value: Any) -> Iterator[str]:
    where = home(value)
    if where and at.split("/")[0] != where:
        yield f"{at} holds {chief}, which stands in {where}/"
    if not where and at.split("/")[0] in ("entries", "core", "values", "plays"):
        yield f"{at} holds {chief}, a value that files share. It stands in shared/, or beside its moves in places/"


def extra_items(
    ns: dict[str, Any], at: str, chief: str, here: list[str], asked: dict[tuple[str, str], set[str]]
) -> Iterator[str]:
    """The items of a file beyond the one it is named after that need their own."""
    core = isinstance(ns[chief], type) and issubclass(ns[chief], words.Core)
    of_one_page = one_taker(at, asked) is not None
    for name in here:
        value = ns[name]
        if name == chief:
            continue
        if isinstance(value, type) and issubclass(value, ALONE) or isinstance(value, words.World):
            yield f"{at} holds {chief} and {name}. One item per file: move {name} to {home(value)}/{snake(name)}.py"
        elif core and isinstance(value, type) and issubclass(value, words.Result) and value in ns[chief].results:
            continue
        elif asked.get((at, name)) and not of_one_page:
            yield f"{at} holds {name}, and {sorted(asked[(at, name)])[0]} takes it from there. What two files use has its own: {home(value) or 'shared'}/{snake(name)}.py"


def unlisted(ns: dict[str, Any], came: dict[str, str], service: Any) -> Iterator[str]:
    for base, attribute in ((words.Entry, "entries"), (words.Around, "shared")):
        for name, value in ns.items():
            if name in came and isinstance(value, type) and issubclass(value, base) and value not in getattr(service, attribute):
                yield f"{service.__name__}.{attribute} does not list {name}, from {came[name]}"


def unused_files(
    came: dict[str, str], texts: dict[str, str], asked: dict[tuple[str, str], set[str]]
) -> Iterator[str]:
    """The files that neither the service nor a play leads to."""
    met = {"service.py"} | {a for a in texts if a.startswith("plays/")}
    new = set(met)
    while new:
        new = {there for (there, _), by in asked.items() if by & met} - met
        met |= new
    told = {n.value for t in texts.values() for n in ast.walk(tree(t)) if isinstance(n, ast.Constant)}
    for at in sorted(a for a in set(texts) - met if not any(n in told for n, f in came.items() if f == a)):
        yield f"nothing in the book uses {at}"
