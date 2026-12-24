"""One mark per journey, which changes when any text of the books it stands on changes."""

from __future__ import annotations

import ast
import hashlib
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from ostler.servicebook.loading import SKIPPED

type Name = tuple[str, str]


@dataclass
class _File:
    """The text of one book file, by the name each part of it defines."""

    front: bool = False
    defined: dict[str, list[ast.stmt]] = field(default_factory=dict)
    taken: dict[str, tuple[str, str | None]] = field(default_factory=dict)
    loose: list[ast.stmt] = field(default_factory=list)
    clear: bool = True


def fingerprints(root: Path, module: str, journeys: Collection[str]) -> dict[str, str]:
    """The mark of each journey of the book, or none at all when an import hides what the books use. Text no journey can be told from counts for them all: the stack, the service files, and any statement that defines nothing."""
    files = _read(root, ".".join(module.split(".")[:2]))
    if not all(file.clear for file in files.values()):
        return {}
    uses = {(home, name): set(_used(files, home, parts)) for home, file in files.items() for name, parts in file.defined.items()}
    for act, screen in list(_pressed_on(files)):
        uses[screen].add(act)
    texts = {(home, name): _text(parts) for home, file in files.items() for name, parts in file.defined.items()}
    shared = _shared(root, files)
    homes = {name: home for home, file in files.items() if home.startswith(f"{module}.") for name in file.defined if name in journeys}
    return {name: _mark(texts, uses, (homes[name], name), shared) for name in journeys if name in homes}


def _mark(texts: dict[Name, str], uses: dict[Name, set[Name]], journey: Name, shared: bytes) -> str:
    found, waiting = {journey}, [journey]
    while waiting:
        fresh = uses[waiting.pop()] - found
        found |= fresh
        waiting += fresh
    mark = hashlib.sha256(shared)
    for home, name in sorted(found):
        mark.update(f"\n{home}.{name}\n{texts[home, name]}".encode())
    return mark.hexdigest()


def _shared(root: Path, files: dict[str, _File]) -> bytes:
    mark = hashlib.sha256()
    for stack in ("stack", *sorted({f"{home.split('.')[1]}/stack" for home in files})):
        for file in sorted(each for each in root.joinpath("services", stack).rglob("*") if each.is_file() and "__pycache__" not in each.parts):
            mark.update(f"\n{file.relative_to(root)}\n".encode() + file.read_bytes())
    for home, file in sorted(files.items()):
        said = [*file.loose, *(part for parts in file.defined.values() for part in parts if file.front)]
        mark.update(f"\n{home}\n{_text(said)}".encode() if said else b"")
    return mark.digest()


def _text(parts: Iterable[ast.stmt]) -> str:
    return "\n".join(map(ast.unparse, parts))


def _read(root: Path, repository: str) -> dict[str, _File]:
    """The files of the repository's books, and the files of other books they import, however far."""
    folder = root.joinpath(*repository.split("."))
    found = [file.relative_to(root).with_suffix("") for file in folder.rglob("*.py")]
    waiting = [".".join(each.parts).removesuffix(".__init__") for each in found if not any(part in SKIPPED for part in each.parts)]
    files: dict[str, _File] = {}
    while waiting:
        home = waiting.pop()
        path = root.joinpath(*home.split("."))
        file = path.with_suffix(".py") if path.with_suffix(".py").is_file() else path / "__init__.py"
        if home in files or not file.is_file():
            continue
        files[home] = _parsed(home, file)
        waiting += [each for of, name in files[home].taken.values() if of.startswith("services.") for each in (of, f"{of}.{name}")]
    return files


def _parsed(home: str, path: Path) -> _File:
    file = _File(front=path.name == "service.py")
    tree = ast.parse(path.read_text(encoding="utf-8"))
    package = home if path.name == "__init__.py" else home.rpartition(".")[0]
    for part in ast.walk(tree):
        if isinstance(part, ast.ImportFrom):
            above = package.split(".")[: len(package.split(".")) - part.level + 1] if part.level else []
            of = ".".join([*above, *([part.module] if part.module else [])])
            file.taken |= {each.asname or each.name: (of, each.name) for each in part.names}
            file.clear &= not (of.startswith("services") and any(each.name == "*" for each in part.names))
        elif isinstance(part, ast.Import):
            file.taken |= {each.asname: (each.name, None) for each in part.names if each.asname}
            file.clear &= not any(each.name.startswith("services") and not each.asname for each in part.names)
        elif isinstance(part, ast.Call) and isinstance(part.func, ast.Name) and part.func.id == "Dependency":
            file.clear = False
    for part in tree.body:
        names = _named(part)
        for name in names:
            file.defined.setdefault(name, []).append(part)
        said = isinstance(part, ast.Expr) and isinstance(part.value, ast.Constant)
        if not names and not said and not isinstance(part, (ast.Import, ast.ImportFrom)):
            file.loose.append(part)
    return file


def _named(part: ast.stmt) -> list[str]:
    """The names a statement defines, and none when it also does something else."""
    if isinstance(part, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        return [part.name]
    targets = part.targets if isinstance(part, ast.Assign) else [part.target] if isinstance(part, ast.AnnAssign) else [part.name] if isinstance(part, ast.TypeAlias) else []
    names = [each.id for each in targets if isinstance(each, ast.Name)]
    return names if len(names) == len(targets) else []


def _used(files: dict[str, _File], home: str, parts: Iterable[ast.AST]) -> Iterator[Name]:
    for each in (inner for part in parts for inner in ast.walk(part)):
        if isinstance(each, ast.Name):
            found = _defined(files, home, each.id)
        elif isinstance(each, ast.Constant) and isinstance(each.value, str) and each.value.isidentifier():
            found = _defined(files, home, each.value)
        elif isinstance(each, ast.Attribute) and isinstance(each.value, ast.Name):
            of, name = files[home].taken.get(each.value.id, ("", None))
            found = _defined(files, f"{of}.{name}" if name else of, each.attr)
        else:
            found = None
        if found:
            yield found


def _defined(files: dict[str, _File], home: str, name: str) -> Name | None:
    """Where a name a file uses is defined, through the files that pass it on."""
    met = set[Name]()
    while home in files and (home, name) not in met:
        met.add((home, name))
        if name in files[home].defined:
            return home, name
        onward = files[home].taken.get(name)
        if onward is None:
            return None
        home, name = onward[0], onward[1] or ""
    return None


def _pressed_on(files: dict[str, _File]) -> Iterator[tuple[Name, Name]]:
    """Each act with the screen it is `on`: a person who is sent to that screen signs in by the act, and no text of the screen names it."""
    for home, file in files.items():
        for name, parts in file.defined.items():
            for part in (inner for one in parts if isinstance(one, ast.ClassDef) for inner in one.body):
                if "on" in _named(part) and isinstance(part, (ast.Assign, ast.AnnAssign)) and part.value:
                    yield from (((home, name), screen) for screen in _used(files, home, [part.value]))
