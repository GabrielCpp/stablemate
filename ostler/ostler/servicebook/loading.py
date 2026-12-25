"""Finds a book's elements by itself. A module of a book in this format gets `ostler.book` from `words`."""

from __future__ import annotations

import builtins
import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import sys
import traceback
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from types import GeneratorType, ModuleType
from typing import Any

from ostler.servicebook import proving, words
from ostler.servicebook.states import mismatch

SKIPPED = ("stack", "decisions", "__pycache__")


class BookError(Exception):
    """The book cannot be read, and the message says what to change."""


class NotSupplied(BookError):
    """An operation needs a setting that nothing in the stack gives."""


def _opened(name: str) -> ModuleType:
    try:
        return importlib.import_module(name)
    except BookError:
        raise
    except Exception as broken:
        raise BookError(f"{name} does not load: {_blamed(broken)}{type(broken).__name__}: {broken}") from broken


def _blamed(broken: Exception) -> str:
    """The line of a book the error comes from, which can sit in another module than the one opened."""
    lines = [frame for frame in traceback.extract_tb(broken.__traceback__) if "/services/" in Path(frame.filename).as_posix()]
    return f"{lines[-1].filename}:{lines[-1].lineno}: " if lines else ""


def forget(package: str) -> None:
    """Have the next import of ``package`` and of all it holds read the files again."""
    for name in [name for name in sys.modules if name == package or name.startswith(f"{package}.")]:
        del sys.modules[name]


def is_new_form(front: Path) -> bool:
    return front.is_file() and "about=" in front.read_text(encoding="utf-8")


def book_folder(root: Path, module: str) -> Path:
    return root.joinpath(*module.split("."))


def _import(name: str, given: Any = None, local: Any = None, names: Any = (), level: int = 0) -> Any:
    if name == "ostler.book" and level == 0:
        return words
    return builtins.__import__(name, given, local, names, level)


class _BookFile(importlib.machinery.SourceFileLoader):
    def exec_module(self, module: ModuleType) -> None:
        module.__dict__["__builtins__"] = {**vars(builtins), "__import__": _import}
        super().exec_module(module)


class _BookFinder(importlib.abc.MetaPathFinder):
    def __init__(self, root: Path) -> None:
        self.root = root

    def find_spec(self, fullname: str, path: Sequence[str] | None, target: ModuleType | None = None) -> Any:
        parts = fullname.split(".")
        if parts[0] != "services" or len(parts) < 3:
            return None
        file = self.root.joinpath(*parts).with_suffix(".py") if "." not in parts[-1] else None
        if file is None or not file.is_file() or not self._new_form(parts):
            return None
        return importlib.util.spec_from_file_location(fullname, file, loader=_BookFile(fullname, str(file)))

    def _new_form(self, parts: list[str]) -> bool:
        if parts[2] != "shared":
            return is_new_form(self.root.joinpath(*parts[:3], "service.py"))
        return any(is_new_form(front) for front in self.root.joinpath(*parts[:2]).glob("*/service.py"))


def _spread(services_dir: str) -> ModuleType:
    others = [str(Path(entry, "services").resolve()) for entry in sys.path if entry and Path(entry, "services").is_dir()]
    portions = [services_dir, *(other for other in others if other != services_dir and not Path(other, "__init__.py").is_file())]
    spec = importlib.machinery.ModuleSpec("services", None, is_package=True)
    spec.submodule_search_locations = list(dict.fromkeys(portions))
    module = importlib.util.module_from_spec(spec)
    vars(module).pop("__file__", None)
    return module


def install(root: Path) -> None:
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    existing = sys.modules.get("services")
    services_dir = str((root / "services").resolve())
    if existing is not None:
        paths = [str(Path(p).resolve()) for p in getattr(existing, "__path__", ())]
        if services_dir not in paths:
            forget("services")
    if "services" not in sys.modules and not (root / "services" / "__init__.py").is_file():
        sys.modules["services"] = _spread(services_dir)
    if not any(isinstance(found, _BookFinder) and found.root == root for found in sys.meta_path):
        sys.meta_path.insert(0, _BookFinder(root))
    importlib.invalidate_caches()


@dataclass
class Book:
    module: str
    service: words.Service
    folder: Path
    elements: dict[str, Any] = field(default_factory=dict)
    names: dict[int, str] = field(default_factory=dict)
    homes: dict[int, str] = field(default_factory=dict)
    unseen: list[words.Unseen] = field(default_factory=list)
    shared_format: int | None = None

    @property
    def vendor(self) -> bool:
        return bool(self.service.documentation)

    @property
    def repository(self) -> str:
        return self.module.split(".")[1]

    def of(self, kind: Any) -> list[Any]:
        return [one for one in self.elements.values() if isinstance(one, type) and issubclass(one, kind)]

    def having(self, kind: Any) -> list[Any]:
        return [one for one in self.elements.values() if isinstance(one, kind)]

    def file(self, element: Any) -> Path:
        home = self.homes[id(element)]
        return self.folder.joinpath(*home.split(".")[len(self.module.split(".")):]).with_suffix(".py")

    def entry(self, element: Any) -> words.Entry:
        kind = next((kind for of, kind in KINDS if issubclass(element, of)), None)
        explicit = getattr(element, "entry", None)
        if explicit is not None:
            matched = next((e for e in self.service.entries if e is explicit or e.name == explicit), None)
            if matched is None:
                raise BookError(f"{element.__name__} names entry {explicit!r}, which {self.module} does not declare")
            if kind is not None and matched.kind not in FITS.get(kind, (kind,)):
                raise BookError(f"{element.__name__} names entry {matched.name} of kind {matched.kind!r}, expected {kind!r}")
            return matched
        feature = self.homes[id(element)].split(".")[len(self.module.split(".")):]
        feature = feature[1:] if feature[:1] == ["surface"] else feature
        for entry in self.service.entries:
            if feature and entry.name == feature[0]:
                return entry
        fitting = [entry for entry in self.service.entries if entry.kind in FITS.get(str(kind), (kind,))]
        if len(fitting) == 1:
            return fitting[0]
        if len(fitting) > 1:
            raise BookError(
                f"{element.__name__} must set `entry=` because {self.module} has multiple {kind} entries: "
                f"{', '.join(entry.name for entry in fitting)}"
            )
        raise BookError(f"{element.__name__} is under no entry point of {self.module}: its folder names none of "
                        f"{', '.join(entry.name for entry in self.service.entries) or 'the book, which has none'}")


KINDS = (
    (words.Endpoint, "http"),
    (words.Rpc, "grpc"),
    (words.Command, "command"),
    (words.Heard, "event"),
    (words.Tick, "clock"),
    (words.Screen, "page"),
    (words.Interaction, "page"),
    (words.Frame, "page"),
)
FITS = {"page": ("page", "desktop", "mobile"), "http": ("http", "files")}
PLACED = (words.Operation, words.Screen, words.Interaction, words.Frame)


class Library:
    """Every book of one root, each read the first time something names it."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.books: dict[str, Book] = {}
        self.reader: Any = None
        install(self.root)

    def book(self, module: str) -> Book:
        if module not in self.books:
            self.books[module] = self._read(module)
        return self.books[module]

    def siblings(self, repository: str) -> list[str]:
        found = sorted(self.root.joinpath("services", repository).glob("*/service.py"))
        return [f"services.{repository}.{front.parent.name}" for front in found if is_new_form(front)]

    def dependencies(self, repository: str) -> list[words.Dependency]:
        """Every other system that a book of the repository, or what its books share, names."""
        modules = [module for name, module in list(sys.modules.items()) if name.startswith(f"services.{repository}.")]
        found = {id(each): each for module in modules for each in vars(module).values() if isinstance(each, words.Dependency)}
        return list(found.values())

    def find(self, ref: Any) -> Any:
        if not isinstance(ref, words.Ref):
            return ref
        return self.named(ref.dependency, ref.name)

    def yielded(self, step: Any) -> Any:
        """The element a journey's step asks for."""
        if not hasattr(step, "of"):
            made = f"{step.gi_code.co_name}(...), a helper with steps of its own: put @fixture(Record) above it" if isinstance(step, GeneratorType) else repr(step)
            raise BookError(f"yield takes a call of the book, such as an element's .by(...), and got {made}")
        found = self.find(step.of)
        if not isinstance(found, type):
            raise BookError(f"yield takes a call of the book, such as an element's .by(...), and got {type(step).__name__} of {found!r}")
        return found

    def asked(self, call: words.Call) -> Any:
        """The operation a call names, by its class or by its name in another book."""
        return self.find(call.operation) if call.dependency is None else self.named(call.dependency, call.operation)

    def named(self, dependency: words.Dependency, name: str) -> Any:
        found = self.book(dependency.book).elements.get(name)
        if found is None:
            raise BookError(f"{dependency.book} has no element named {name}")
        return found

    def home(self, element: Any) -> Book:
        for book in self.books.values():
            if id(element) in book.homes:
                return book
        module = getattr(element, "__module__", "")
        for size in (3, 2):
            name = ".".join(module.split(".")[:size])
            if is_new_form(book_folder(self.root, name) / "service.py"):
                return self.book(name)
        raise BookError(f"no book declares {getattr(element, '__name__', element)}")

    def _read(self, module: str) -> Book:
        folder = book_folder(self.root, module)
        if not (folder / "service.py").is_file():
            raise BookError(f"no book {module} under {self.root}")
        service = _opened(f"{module}.service").service
        book = Book(module, service, folder, shared_format=self._shared_format(module))
        for file in sorted(folder.rglob("*.py")):
            inside = file.relative_to(folder).with_suffix("").parts
            if inside == ("service",) or any(part in SKIPPED for part in inside):
                continue
            name = ".".join((module, *inside))
            self._collect(book, name, _opened(name))
        prefix = f"{module}."
        book.unseen = [one for one in words.Unseen.made if one.module.startswith(prefix)]
        return book

    def _shared_format(self, module: str) -> int | None:
        parts = module.split(".")
        if len(parts) < 3 or parts[1] == "third_party":
            return None
        init = self.root / "services" / parts[1] / "shared" / "__init__.py"
        if not init.is_file():
            return None
        mod = _opened(f"services.{parts[1]}.shared")
        fmt = getattr(mod, "format", None)
        return fmt if isinstance(fmt, int) else None

    def _collect(self, book: Book, name: str, module: ModuleType) -> None:
        for called, value in vars(module).items():
            ours = getattr(value, "__module__", None) == name
            if (isinstance(value, type) and issubclass(value, words.Element) and ours) or (
                isinstance(value, proving.Fixture) and ours
            ):
                self._keep(book, name, value.__name__, value)
            elif isinstance(value, (words.Actor, words.Dependency, words.Flag)) and id(value) not in book.homes:
                book.homes[id(value)] = name
                book.names[id(value)] = called
                if f"{book.module}.shared" not in name:
                    book.elements.setdefault(f"{called}@{name}", value)

    def _keep(self, book: Book, home: str, name: str, value: Any) -> None:
        if name in book.elements:
            raise BookError(f"{book.module} has two elements named {name}")
        operation = isinstance(value, type) and issubclass(value, words.Operation)
        for called, each in (value.takes or (value.does and value.does.takes) or {}).items() if operation else ():
            if not isinstance(each, (words.Field, words.Group, words.Actor)):
                raise BookError(f"{name} takes {called}, and what it names there is no field")
        if isinstance(value, type) and (wrong := mismatch(value)):
            raise BookError(f"{name} {wrong}")
        book.elements[name] = value
        book.homes[id(value)], book.names[id(value)] = home, name


_HELD: ContextVar[dict[Path, Library] | None] = ContextVar("held libraries", default=None)


@contextmanager
def held_libraries() -> Iterator[None]:
    """While it is open, every command that opens the same root reads the same library. The books must not change in between."""
    token = _HELD.set({})
    try:
        yield
    finally:
        _HELD.reset(token)


def open_library(root: Path) -> Library:
    """The library of a root: the one being held, or one read for this call alone."""
    held = _HELD.get()
    if held is None:
        return Library(root)
    place = root.resolve()
    if place not in held:
        held[place] = Library(root)
    return held[place]
