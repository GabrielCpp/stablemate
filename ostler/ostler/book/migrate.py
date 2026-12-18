"""`ostler book migrate`: a book sorted by kind of element becomes one sorted by feature. Without a plan the command
proposes one, a line per definition or file with the place it goes to, and changes nothing. With a plan it makes the
moves, rewrites every import, and loads the book before and after. A book that says anything else after the moves gets
every file back."""

from __future__ import annotations

import argparse
import ast
import importlib
import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ostler.book.features import KINDS, SHARED
from ostler.book.proposal import FEATURE_FILES, Proposal
from ostler.book.relocate import Origin, Refused, Relocation, Tree, bound, in_order, used, wrapped

if TYPE_CHECKING:
    from ostler.book.service import Service

def read_plan(text: str) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 2:
            raise Refused(f"plan line {number}: write what moves and where it goes, separated by a tab")
        rows.append((parts[0], parts[1]))
    if not rows:
        raise Refused("the plan holds no move")
    return rows


@dataclass
class Migration:
    """One plan carried out on a book's files, with what it takes to put them back."""

    root: Path
    module: str
    before: dict[Path, bytes | None] = field(default_factory=dict)

    @property
    def folder(self) -> Path:
        return self.root.joinpath(*self.module.split("."))

    def carry_out(self, rows: list[tuple[str, str]]) -> list[str]:
        tree = Tree(self.root)
        homes: dict[Origin, str] = {}
        files: list[tuple[Path, Path]] = []
        for source, target in rows:
            goes = self._inside(target)
            path, _, name = source.partition("::")
            if not name:
                files += self._files(self._inside(path), goes)
                continue
            if goes.suffix != ".py":
                raise Refused(f"{source} is a definition, and {target} is no Python file")
            homes[Origin(self._dotted(self._inside(path)), name)] = self._dotted(goes)
        changed = Relocation(tree, homes).texts() if homes else {}
        for path, text in changed.items():
            self._write(path, None if text is None else text.encode())
        for path, goes in files:
            if goes.exists():
                raise Refused(f"{goes} exists already")
            self._write(goes, path.read_bytes())
            self._write(path, None)
        return [p.relative_to(self.root).as_posix() for p in sorted(self.before)]

    def gather(self) -> None:
        """Has `service.py` gather the feature folders in place of the lists it names."""
        path = self.folder / "service.py"
        text = gathered(path.read_text(encoding="utf-8"), self._held())
        if text is not None:
            self._write(path, text.encode())
            self._drop_registers()

    def _held(self) -> dict[str, set[str]]:
        """The names of the elements each `Service` field lists from outside the feature folders."""
        service = importlib.import_module(f"{self.module}.service").service
        tree = Tree(self.root)
        under = {name for module in tree.modules.values() if module.name.startswith(self.module + ".")
                 and (module.path in self.before or module.path.name in FEATURE_FILES) for name in module.definitions}
        return {field: {cls.__name__ for cls in getattr(service, field)} - under for field in KINDS}

    def _drop_registers(self) -> None:
        """Deletes each module that only lists elements once nothing imports it."""
        again = True
        while again:
            again = False
            tree = Tree(self.root)
            read = {name for m in tree.modules.values() for o in m.imports.values() for name in (o.module, f"{o.module}.{o.name}")}
            for module in tree.modules.values():
                if not module.name.startswith(self.module + ".") or module.name in read or module.path.name == "service.py":
                    continue
                if module.imports and all(_lists(statement) for statement in module.definitions.values()) and module.path in self.before:
                    if any(m.name.startswith(module.name + ".") for m in tree.modules.values()):
                        continue
                    self._write(module.path, None)
                    again = True

    def prose(self) -> list[tuple[str, str]]:
        """The docstring of each module the moves removed."""
        gone = [(path, held) for path, held in sorted(self.before.items()) if held is not None and path.suffix == ".py" and not path.exists()]
        return [(path.relative_to(self.root).as_posix(), text) for path, held in gone if (text := ast.get_docstring(ast.parse(held)))]

    def put_back(self) -> None:
        for path, held in self.before.items():
            if held is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(held)
        self._prune()

    def _write(self, path: Path, data: bytes | None) -> None:
        self.before.setdefault(path, path.read_bytes() if path.exists() else None)
        if data is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self._prune()

    def _prune(self) -> None:
        for path in self.before:
            here = path.parent
            while here != self.folder and here.is_relative_to(self.folder) and here.is_dir() and not any(p.name != "__pycache__" for p in here.iterdir()):
                for cache in here.glob("__pycache__/*"):
                    cache.unlink()
                for cache in here.glob("__pycache__"):
                    cache.rmdir()
                here.rmdir()
                here = here.parent

    def _inside(self, relative: str) -> Path:
        path = (self.folder / relative).resolve()
        if not path.is_relative_to(self.folder.resolve()):
            raise Refused(f"{relative} is outside the book")
        bad = [part for part in Path(relative).parts if Path(relative).parts[0] not in SHARED
               and not part.removesuffix(".py").removesuffix(".md").replace("-", "_").isidentifier()]
        if bad:
            raise Refused(f"{relative}: {bad[0]!r} is no name a module can have")
        return self.folder / relative

    def _files(self, source: Path, target: Path) -> list[tuple[Path, Path]]:
        if source.is_dir():
            return [(path, target / path.relative_to(source)) for path in sorted(source.rglob("*")) if path.is_file() and "__pycache__" not in path.parts]
        if not source.is_file():
            raise Refused(f"{source} does not exist")
        return [(source, target)]

    def _dotted(self, path: Path) -> str:
        parts = path.relative_to(self.root).with_suffix("").parts
        return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _lists(statement: ast.stmt) -> bool:
    value = getattr(statement, "value", None)
    return isinstance(value, (ast.Tuple, ast.List)) and all(isinstance(e, ast.Name) for e in value.elts)


def gathered(text: str, outside: dict[str, set[str]]) -> str | None:
    """`service.py` with `features=Features(__package__)` in place of each list whose elements all sit in a feature folder.
    None when the service gathers already, or names a list it builds on the spot."""
    tree = ast.parse(text)
    call = next((s.value for s in tree.body if isinstance(s, (ast.Assign, ast.AnnAssign)) and bound(s) == "service" and isinstance(s.value, ast.Call)), None)
    if call is None or any(k.arg == "features" for k in call.keywords):
        return None
    named = [k for k in call.keywords if k.arg in KINDS and isinstance(k.value, (ast.Name, ast.Attribute, ast.Tuple)) and not outside[k.arg]]
    if not named:
        return None
    lines = text.splitlines()
    rows = {n for k in named for n in range(k.lineno - 1, k.end_lineno or k.lineno)}
    shared_rows = {n for k in call.keywords if k not in named for n in range(k.lineno - 1, k.end_lineno or k.lineno)}
    if rows & shared_rows:
        return None
    first = min(rows)
    indent = lines[first][:len(lines[first]) - len(lines[first].lstrip())]
    kept = [f"{indent}features=Features(__package__)," if n == first else line for n, line in enumerate(lines) if n == first or n not in rows]
    return _unread_imports_out("\n".join(kept) + "\n", {n for k in named for n in used(k.value)})


def _unread_imports_out(text: str, names: set[str]) -> str:
    tree = ast.parse(text)
    reads = {n for s in tree.body if not isinstance(s, (ast.Import, ast.ImportFrom)) for n in used(s)}
    lines: list[str | None] = [*text.splitlines()]
    added = False
    for node in tree.body:
        if not isinstance(node, ast.ImportFrom):
            continue
        base = "." * node.level + (node.module or "")
        kept = [a for a in node.names if (a.asname or a.name) in reads or (a.asname or a.name) not in names]
        own = base == "ostler.book" and not added
        if len(kept) == len(node.names) and not own:
            continue
        words = [f"{a.name} as {a.asname}" if a.asname else a.name for a in kept] + (["Features"] if own else [])
        added = added or own
        fresh = wrapped(base, sorted(words, key=in_order), "") if words else None
        lines[node.lineno - 1:node.end_lineno] = [fresh, *([None] * ((node.end_lineno or node.lineno) - node.lineno))]
    out = "\n".join(line for line in lines if line is not None) + "\n"
    if added:
        return out
    last = max((s.end_lineno or 0 for s in tree.body if isinstance(s, ast.ImportFrom) and s.module == "__future__"), default=0)
    rows = out.splitlines()
    return "\n".join([*rows[:last], "", "from ostler.book import Features", *rows[last:]]) + "\n"


def said(service: Service[Any], module: str) -> list[list[Any]]:
    """Everything the book says, without where it says it: what a move leaves as it was."""
    from ostler.book.search import items

    return sorted([item.kind, item.name, list(item.lines)] for item in items(service, module))


def asked(module: str) -> list[list[Any]]:
    """What the book says when a fresh process loads it."""
    done = subprocess.run([sys.executable, "-m", "ostler.book.migrate", module], capture_output=True, text=True, timeout=300, check=False)
    if done.returncode:
        raise Refused(f"the book does not load:\n{chr(10).join(done.stderr.strip().splitlines()[-4:])}")
    return json.loads(done.stdout.splitlines()[-1])


def add_migrate(commands: Any) -> None:
    """The `migrate` verb of `ostler book`."""
    parser = commands.add_parser("migrate", help="migrate a book to the next format version or feature layout: print the proposed moves, or carry out an edited plan")
    parser.add_argument("service", nargs="?")
    parser.add_argument("--all", action="store_true", help="migrate all new-form books of the repository atomically")
    parser.add_argument("--app", action="append", default=[], help="the app's root (or repo=path); repeatable")
    parser.add_argument("--plan", metavar="FILE", help="the moves to carry out, as the command printed them and you corrected them; without it nothing changes")


def steady(entries: list[list[Any]], again: list[list[Any]]) -> set[tuple[str, str]]:
    """The entries that read the same in two loads. A scene that draws a random id does not, and is compared by name."""
    return {(kind, name) for kind, name, lines in entries if [kind, name, lines] in again}


def compared(entries: list[list[Any]], same: set[tuple[str, str]]) -> list[list[Any]]:
    return sorted([kind, name, lines if (kind, name) in same else []] for kind, name, lines in entries)


def cmd_migrate(service: Service[Any], args: argparse.Namespace) -> int:
    from ostler.book.index import book_root

    root = Path(book_root(os.getcwd()))
    if args.plan is None:
        rows = Proposal(service, args.service, Tree(root)).rows()
        for source, target in rows:
            print(f"{source}\t{target}")
        if not rows:
            print("nothing to move", file=sys.stderr)
        return 0
    migration = Migration(root, args.service)
    try:
        loads = asked(args.service), asked(args.service)
        same = steady(*loads)
        before = compared(loads[0], same)
        rows = read_plan(Path(args.plan).read_text(encoding="utf-8"))
        migration.carry_out(rows)
        migration.gather()
        after = compared(asked(args.service), same)
        if after != before:
            raise Refused("the book says something else after the moves:\n" + "\n".join(_differs(before, after)))
    except (Refused, OSError, SyntaxError) as refused:
        migration.put_back()
        print(f"error: {refused}\nevery file is as it was", file=sys.stderr)
        return 1
    for path, held in sorted(migration.before.items()):
        word = "wrote" if held is None else "changed" if path.exists() else "removed"
        print(f"{word} {path.relative_to(root).as_posix()}")
    for path, text in migration.prose():
        print(f"the text of {path} has no file now, put what still holds where it belongs:\n{text}")
    print(f"moved {len(rows)}, and the book says what it said: {len(after)} entries")
    return 0


def _differs(before: list[list[Any]], after: list[list[Any]]) -> list[str]:
    return [f"- {sign} {kind} {name}" for sign, ours, theirs in (("gone:", before, after), ("new:", after, before))
            for kind, name, lines in ours if [kind, name, lines] not in theirs][:20]


if __name__ == "__main__":
    from ostler.book.cli import load

    loaded = load(sys.argv[1])
    print(json.dumps(said(loaded, sys.argv[1])))
