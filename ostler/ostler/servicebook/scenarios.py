"""Holds the use cases of a repository's manuals against the scenarios its books play."""

from __future__ import annotations

import ast
import inspect
import json
import re
import textwrap
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from ostler import markdown
from ostler._vendor.stablemate_core import books as core_books
from ostler.servicebook import words
from ostler.servicebook.loading import Book, BookError, Library

_CASE = re.compile(r"^(?P<level>#{2,6} )?(?:\*\*)?(?P<code>(?:[A-Z]+-)?U\d+)\.(?:\*\*)?\s+(?P<wants>\S.*)$")
_STEP = re.compile(r"^\d+\.\s+(?P<text>\S.*)$")
_RESULT = re.compile(r"^(?:\*\*)?Result:(?:\*\*)?\s*(?P<text>\S.*)?$")
_POINTER = re.compile(r"\s*\(\[[^\]]*\]\([^)]*\)(?:,? (?:and )?\[[^\]]*\]\([^)]*\))*\)")
_BULLET = re.compile(r"^\s*[-*]\s+")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
FILE = "proving/scenarios.py"
OVER = ("delivered", "superseded")


@dataclass(frozen=True)
class UseCase:
    page: str
    code: str
    wants: str
    steps: tuple[str, ...]

    @property
    def at(self) -> str:
        return f"{self.page}#{self.code}"

    @property
    def name(self) -> str:
        parts = re.split(r"[^A-Za-z0-9]+", f"{Path(self.page).stem} {self.code}")
        return "".join(part[:1].upper() + part[1:] for part in parts)


@dataclass
class _Open:
    code: str
    wants: list[str]
    steps: list[list[str]] = field(default_factory=list)
    into: list[str] | None = None


def plain(text: str) -> str:
    """One step as a scenario quotes it: on one line, with no pointer to the design."""
    return " ".join(_LINK.sub(r"\1", _POINTER.sub("", text)).split())


def case_named(line: str) -> tuple[str, str] | None:
    """The number of the use case a line of a manual opens, and what the person wants."""
    opened = _CASE.match(line)
    return (opened["code"], plain(opened["wants"])) if opened else None


def read_manual(path: Path, page: str) -> tuple[UseCase, ...]:
    """The use cases of one manual. A manual that says it has some and gives none that can be read is refused."""
    return read_manual_text(path.read_text(encoding="utf-8"), page)


def read_manual_text(text: str, page: str) -> tuple[UseCase, ...]:
    """Parse one manual's use cases from *text*."""
    lines = text.splitlines()
    cases: list[_Open] = []
    now: _Open | None = None
    for line in lines:
        if opened := _CASE.match(line):
            now = _Open(opened["code"], [opened["wants"]])
            now.into = None if opened["level"] else now.wants
            cases.append(now)
        elif line.startswith("#"):
            now = None
        elif now is not None:
            _take(now, line)
    said = any(re.match(r"^#{2,6} Use cases\s*$", line) for line in lines)
    if said and not cases:
        raise BookError(f"{page} has a section of use cases and names none: start each with its number, such as `U1. `")
    seen = set[str]()
    for each in cases:
        if not each.steps:
            raise BookError(f"{page}: {each.code} has no numbered step")
        if each.code in seen:
            raise BookError(f"{page} names {each.code} twice")
        seen.add(each.code)
    return tuple(UseCase(page, each.code, plain(" ".join(each.wants)), tuple(plain(" ".join(one)) for one in each.steps)) for each in cases)


def _take(now: _Open, line: str) -> None:
    if step := _STEP.match(line):
        now.into = [step["text"]]
        now.steps.append(now.into)
    elif (result := _RESULT.match(line)) and now.steps:
        now.into = ["Result:", result["text"] or ""]
        now.steps.append(now.into)
    elif not line.strip():
        if now.into is now.wants or (now.into and now.into[0] == "Result:"):
            now.into = None
    elif now.into is not None:
        if not line[0].isspace() and now.into is not now.wants and now.into[0] != "Result:" and now.into[-1] == "":
            now.into = None
            return
        now.into.append(_BULLET.sub("", line).strip())
        return
    if not line.strip() and now.into is not None:
        now.into.append("")


def _product_repos(library: Library, repository: str) -> list[str]:
    """*repository* plus every sibling repository bound to the same product via `product.yml`."""
    repos = [repository]
    if product := core_books.repo_product(library.root, repository):
        repos.extend(repo for repo in core_books.product_repositories(library.root, product) if repo != repository)
    return repos


def _product_siblings(library: Library, repository: str) -> list[str]:
    """Every service book of *repository* plus sibling repositories bound to the same product via `product.yml`."""
    found: list[str] = []
    for repo in _product_repos(library, repository):
        found.extend(mod for mod in library.siblings(repo) if mod not in found)
    return found


def _played_keys(book: Book, manual: str) -> tuple[str, ...]:
    """The manual reference keys a scenario matches across its own repository and product siblings."""
    prefix = f"services/{book.repository}/"
    if manual.startswith(prefix):
        return (manual, manual.removeprefix(prefix))
    if manual.startswith(("products/", "services/")):
        return (manual,)
    return (manual, f"{prefix}{manual}")


def manuals(library: Library, repository: str) -> list[tuple[Path, str]]:
    found: list[tuple[Path, str]] = []
    for repo in _product_repos(library, repository):
        folder = library.root / "services" / repo
        base = folder if repo == repository else library.root
        found.extend(
            (path, path.relative_to(base).as_posix())
            for path in sorted(folder.glob("systems/*/manuals/**/*.md"))
            if path.name != "index.md"
        )
    if product := core_books.repo_product(library.root, repository):
        pmanuals = library.root / "products" / product / "manuals"
        if pmanuals.is_dir():
            found.extend(
                (path, path.relative_to(library.root).as_posix())
                for path in sorted(pmanuals.glob("**/*.md"))
                if path.name != "index.md"
            )
    return found


def use_cases(library: Library, repository: str) -> tuple[list[UseCase], list[str]]:
    """Every use case of the repository's manuals, and why each manual that cannot be read cannot."""
    found: list[UseCase] = []
    refused: list[str] = []
    for path, page in manuals(library, repository):
        try:
            found += read_manual(path, page)
        except BookError as error:
            refused.append(str(error))
    return found, refused


def of_book(book: Book) -> list[type[words.Journey]]:
    return [each for each in book.of(words.Journey) if each.manual]


def homes(library: Library, repository: str) -> list[str]:
    """The books that answer for the use cases: a person meets a product on its screens, when it has any."""
    books = [each for each in map(library.book, _product_siblings(library, repository)) if each.service.entries and not each.vendor]
    paged = [each.module for each in books if any(entry.kind in ("page", "desktop", "mobile") for entry in each.service.entries)]
    return paged or [each.module for each in books]


def unwritten(library: Library, book: Book) -> tuple[list[UseCase], list[str]]:
    """The use cases no book of the repository or its product siblings has a scenario for, and unreadable manuals."""
    cases, refused = use_cases(library, book.repository)
    if not cases:
        return [], refused
    played = {
        key
        for module in _product_siblings(library, book.repository)
        for sibling in (library.book(module),)
        for each in of_book(sibling)
        for key in _played_keys(sibling, each.manual)
    }
    return [each for each in cases if not (set(_played_keys(book, each.at)) & played)], refused


def unplayed(library: Library, book: Book) -> Iterator[str]:
    if book.module not in homes(library, book.repository):
        return
    left, refused = unwritten(library, book)
    yield from refused
    yield from (f"{each.page}: {each.code} has no scenario: {each.wants}" for each in left)


@dataclass
class _Section:
    text: str
    missing: bool
    due: ast.expr | None
    lacks: str = ""
    body: list[ast.stmt] = field(default_factory=list)


def _quoted(statement: ast.stmt) -> _Section | None:
    call = statement.value.value if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Yield) else None
    if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "step"):
        return None
    text = call.args[0].value if call.args and isinstance(call.args[0], ast.Constant) else ""
    given = {each.arg: each.value for each in call.keywords}
    lacks = given.get("missing")
    said = str(lacks.value) if isinstance(lacks, ast.Constant) else ast.unparse(lacks) if lacks is not None else ""
    return _Section(plain(str(text)), "missing" in given, given.get("due"), said)


def _sections(scenario: type[words.Journey]) -> tuple[list[_Section], set[str]]:
    tree = ast.parse(textwrap.dedent(inspect.getsource(scenario.steps)))
    function = tree.body[0]
    assert isinstance(function, ast.FunctionDef)
    found: list[_Section] = []
    for statement in function.body:
        if section := _quoted(statement):
            found.append(section)
        elif found:
            found[-1].body.append(statement)
    return found, _answered(function)


def _names(node: ast.AST) -> set[str]:
    return {each.id for each in ast.walk(node) if isinstance(each, ast.Name)}


def _answered(function: ast.FunctionDef) -> set[str]:
    """The names that hold an answer of the app, or something read from one."""
    held = set[str]()
    while True:
        before = len(held)
        for node in ast.walk(function):
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None and (
                any(isinstance(each, ast.Yield) for each in ast.walk(node.value)) or _names(node.value) & held
            ):
                for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                    held |= _names(target)
        if len(held) == before:
            return held


def _waits(statement: ast.stmt) -> bool:
    if not isinstance(statement, (ast.Expr, ast.Assign)):
        return False
    for call in ast.walk(statement):
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "asked":
            return True
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "until" and len(call.args) > 1:
            shows = call.args[1]
            if not isinstance(shows, ast.Lambda) or _names(shows.body) & {each.arg for each in shows.args.args}:
                return True
    return False


def _shows(section: _Section, answered: set[str]) -> bool:
    return any(_waits(each) or (isinstance(each, ast.Assert) and bool(_names(each.test) & answered)) for each in section.body)


def _milestone(scenario: type[words.Journey], due: ast.expr) -> str:
    """The folder a step names, written in the step or in a name of its file."""
    if isinstance(due, ast.Name):
        return str(getattr(inspect.getmodule(scenario), due.id, due.id))
    return str(due.value) if isinstance(due, ast.Constant) else ast.unparse(due)


def held(scenario: type[words.Journey]) -> list[dict[str, str]]:
    """Each step a scenario quotes, with what the app lacks for it or the milestone it waits on."""
    return [
        {"text": each.text, **({"missing": each.lacks or "what the step needs"} if each.missing else {}),
         **({"due": _milestone(scenario, each.due)} if each.due is not None else {})}
        for each in _sections(scenario)[0]
    ]


def over(root: Path, milestone: str) -> str:
    """Why nothing can wait on a milestone, or an empty text while it still has work to deliver."""
    page = root / milestone / "milestone.md"
    if not milestone or not page.is_file():
        return "no milestone is there"
    status = str((markdown.split(page.read_text(encoding="utf-8")).frontmatter or {}).get("status") or "")
    return f"it is {status}: prove the step, or say with `missing` what the app lacks" if status in OVER else ""


def _told(library: Library, scenario: type[words.Journey], case: UseCase) -> Iterator[str]:
    sections, answered = _sections(scenario)
    name = scenario.__name__
    for number, wanted in enumerate(case.steps, start=1):
        if number > len(sections):
            yield f'{name} leaves out step {number} of {case.at}: "{wanted}"'
            continue
        section = sections[number - 1]
        if section.text != wanted:
            yield f'{name}, step {number} reads "{section.text}", and {case.at} says "{wanted}"'
        if section.missing:
            return
        if section.due is not None:
            milestone = _milestone(scenario, section.due)
            if why := over(library.root, milestone):
                yield f"{name}, step {number} waits on {milestone}, and {why}"
            return
        if not _shows(section, answered):
            yield f'{name}, step {number} shows nothing: after "{wanted}", assert what an answer of the app holds, or wait for it with `until`'
    if len(sections) > len(case.steps):
        yield f"{name} has {len(sections)} steps, and {case.at} has {len(case.steps)}"


def faults(library: Library, book: Book) -> Iterator[str]:
    """What keeps each scenario of the book from proving its use case."""
    written = of_book(book)
    if not written:
        return
    known = {each.at: each for each in use_cases(library, book.repository)[0]}
    for scenario in written:
        case = known.get(scenario.manual)
        if case is None:
            yield f"{scenario.__name__} plays {scenario.manual}, and no manual has that use case"
        else:
            yield from _told(library, scenario, case)


def scenarios(library: Library, book: Book, *, write: bool = False) -> int:
    """List each use case with the scenario that plays it. A use case with none, or with one that proves nothing, fails."""
    left, refused = unwritten(library, book)
    cases, _ = use_cases(library, book.repository)
    home = homes(library, book.repository)
    mine = book.module in home
    made = draft(book, left) if write and left and mine else None
    broken = [*refused, *faults(library, book)]
    by_case: dict[str, list[str]] = {}
    for module in _product_siblings(library, book.repository):
        sibling = library.book(module)
        for each in of_book(sibling):
            for key in _played_keys(sibling, each.manual):
                by_case.setdefault(key, []).append(f"{module}.{each.__name__}")
    for case in cases:
        if played := by_case.get(case.at):
            print(f"{case.at}  {', '.join(played)}")
    for each in left:
        print(f"{each.page}: {each.code} has no scenario: {each.wants}" + ("" if mine else f" ({', '.join(home)} answers for it)"))
    for each in broken:
        print(each)
    if made is not None:
        print(f"wrote {len(left)} scenarios to {made}: fill in what each step does and what the app then shows")
    print(f"{book.module}: {len(cases)} use cases, {len(left)} with no scenario, {len(broken)} broken")
    return 1 if (left and mine) or broken else 0


def draft(book: Book, cases: Sequence[UseCase]) -> Path:
    """Write one scenario for each use case, with each step quoted and nothing yet shown for it."""
    file = book.folder / FILE
    held = file.read_text(encoding="utf-8") if file.is_file() else ""
    home = "ostler.servicebook" if book.service.format >= 1 else "ostler.book"
    if not held:
        held = f'"""The use cases of the manuals, played."""\n\nfrom {home} import Journey, step\n'
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(held.rstrip("\n") + "\n" + "".join(_class(each) for each in cases), encoding="utf-8")
    return file


def _class(case: UseCase) -> str:
    sentence = case.wants.replace("\\", "\\\\").replace('"""', "'''")
    sentence = sentence[:-1] + "'" if sentence.endswith('"') else sentence
    steps = "".join(f"        yield step({_literal(each)})\n" for each in case.steps)
    return (
        f'\n\nclass {case.name}(Journey):\n    """{sentence}"""\n\n    manual = {json.dumps(case.at)}\n\n'
        f"    def steps(self):\n{steps}"
    )


def _literal(text: str) -> str:
    lines = textwrap.wrap(text, 90, drop_whitespace=False, break_long_words=False, break_on_hyphens=False)
    if len(lines) == 1:
        return json.dumps(text, ensure_ascii=False)
    return "\n" + "".join(f"            {json.dumps(each, ensure_ascii=False)}\n" for each in lines) + "        "
