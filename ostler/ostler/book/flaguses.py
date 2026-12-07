"""The flags an app's code reads, found in its source: one reader per language finds each LaunchDarkly evaluation with
its key, file and line and the values the code compares it with. The part a file sits in is the stack service whose
image is built from the file's folder, and the setting is the variable that part reads the flag service's address from."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from ostler._vendor.stablemate_core.config import ConfigError
from ostler.book.dependencies import Flag
from ostler.book.service import Service

GO_CALL = re.compile(r"\.(?:String|Bool|Int|Float64|JSON)Variation(?:Detail)?(?:Ctx)?\(\s*(?:ctx\s*,\s*)?([^,()]+(?:\(\))?)\s*,")
GO_ASSIGN = re.compile(r"(\w+)\s*(?:,\s*\w+\s*)?:?=\s*[\w.]+\.(?:String|Bool|Int|Float64|JSON)Variation")
GO_CONST = re.compile(r'^\s*(?:const\s+)?(\w+)\s*(?:\w+\s*)?=\s*"([^"]+)"', re.M)
GO_SETTING = re.compile(r'os\.(?:Getenv|LookupEnv)\("(\w+)"\)')
TS_CALL = re.compile(r"\.variation(?:Detail)?\(\s*([^,()]+(?:\(\))?)\s*,")
TS_ASSIGN = re.compile(r"(?:const|let|var)\s+(\w+)\s*=\s*[\w.?]+\.variation")
TS_CONST = re.compile(r"""(?:const|let|var)\s+(\w+)\s*=\s*['"]([^'"]+)['"]""")
TS_SETTING = re.compile(r"(?:import\.meta\.env|process\.env)\.(\w+)")
COMPARED = r"""(?:{var}\s*[!=]==?\s*(?P<a>["'][^"']*["'])|(?P<b>["'][^"']*["'])\s*[!=]==?\s*{var})"""
LITERAL = re.compile(r"""["']([^"']*)["']""")
CONTEXT = re.compile(r"context:\s*\{\{\s*repo\s*\}\}/([\w./-]+)")
ADDRESS_WORDS = ("URI", "URL")
SCAN = 40


@dataclass(frozen=True)
class FlagUse:
    """One evaluation of a flag in the app's code."""

    key: str
    path: str
    line: int
    part: str
    setting: str
    compared: tuple[str, ...]


@dataclass(frozen=True)
class Language:
    suffixes: tuple[str, ...]
    call: re.Pattern[str]
    assign: re.Pattern[str]
    const: re.Pattern[str]
    setting: re.Pattern[str]


GO = Language((".go",), GO_CALL, GO_ASSIGN, GO_CONST, GO_SETTING)
TYPESCRIPT = Language((".ts", ".tsx", ".js", ".jsx", ".svelte", ".mjs"), TS_CALL, TS_ASSIGN, TS_CONST, TS_SETTING)
LANGUAGES = (GO, TYPESCRIPT)


def language_of(path: str) -> Language | None:
    return next((language for language in LANGUAGES if path.endswith(language.suffixes)), None)


def key_of(expression: str, constants: dict[str, str], everywhere: dict[str, str] | None = None) -> str | None:
    """The key an argument names: a literal, a constant of the caller's folder, or a constant another package qualifies."""
    literal = LITERAL.fullmatch(expression.strip())
    if literal:
        return literal.group(1)
    name = expression.strip().rsplit(".", 1)[-1]
    if name in constants:
        return constants[name]
    return (everywhere or {}).get(name) if "." in expression else None


def reader_call(name: str) -> re.Pattern[str]:
    """A call of the app's own function `name` that takes a flag key as its first argument after an optional context."""
    return re.compile(r"\b" + re.escape(name) + r"\(\s*(?:ctx\s*,\s*)?([^,()]+)\s*[,)]")


def compared(lines: list[str], at: int, language: Language, sdk: bool = True) -> tuple[str, ...]:
    """The literals the code compares the evaluation with, and the default an SDK call passes, from the call to the end of
    its block."""
    found: list[str] = []
    call = lines[at]
    arguments = call_arguments(call, call.find("Variation(") if language is GO else call.find("variation("))
    default = LITERAL.fullmatch(arguments[-1].strip()) if sdk and len(arguments) > 1 else None
    if default:
        found.append(default.group(1))
    assigned = language.assign.search(call)
    names = [assigned.group(1)] if assigned else []
    pattern = re.compile(COMPARED.format(var=r"\b" + names[0] + r"\b")) if names else None
    same_line = re.compile(COMPARED.format(var=r"\)"))
    for line in lines[at:at + SCAN]:
        for match in (pattern.finditer(line) if pattern else ()):
            found.append((match.group("a") or match.group("b"))[1:-1])
        if line is call:
            for match in same_line.finditer(line):
                found.append((match.group("a") or match.group("b"))[1:-1])
        if line.startswith("}") and line is not call:
            break
    return tuple(dict.fromkeys(found))


def call_arguments(line: str, start: int) -> list[str]:
    """The top-level arguments of the call whose name starts at `start`, as far as the line holds them."""
    opened = line.find("(", start)
    out, depth, current = [], 0, ""
    for char in line[opened + 1:]:
        if char == ")" and depth == 0:
            break
        if char == "," and depth == 0:
            out.append(current)
            current = ""
            continue
        depth += {"(": 1, ")": -1}.get(char, 0)
        current += char
    return [*out, current]


def parts_of(app: Path) -> dict[str, str]:
    """Each folder of the app a stack service builds its image from, with the part the service is the address of."""
    from ostler.environments import spec

    out: dict[str, str] = {}
    try:
        catalog = spec.load(app, app)
    except (OSError, ValueError, ConfigError):
        return out
    for service in catalog.services.values():
        try:
            built = CONTEXT.search(service.define.read_text(encoding="utf-8"))
        except OSError:
            continue
        if built and service.address:
            out[built.group(1).strip("/")] = service.address
    return out


def part_of(path: str, parts: dict[str, str]) -> str:
    best = max((folder for folder in parts if path == folder or path.startswith(folder + "/")), key=len, default="")
    return parts[best] if best else path.split("/", 1)[0]


def tracked(app: Path) -> list[str]:
    done = subprocess.run(["git", "-C", str(app), "ls-files"], capture_output=True, text=True, check=False)
    return [line for line in done.stdout.splitlines() if language_of(line) and "node_modules/" not in line]


def sources(app: Path, ignored: Callable[[str], bool]) -> tuple[dict[str, str], dict[str, dict[str, str]], dict[str, str]]:
    """The text of each tracked source file, the constants of each folder, and every constant by name."""
    texts = {path: (app / path).read_text(encoding="utf-8", errors="replace") for path in tracked(app) if not ignored(path)}
    constants: dict[str, dict[str, str]] = {}
    for path, text in texts.items():
        language = language_of(path)
        assert language is not None
        constants.setdefault(str(Path(path).parent), {}).update(dict(language.const.findall(text)))
    everywhere = {name: value for folder in constants.values() for name, value in folder.items()}
    return texts, constants, everywhere


def flag_uses(app_root: str, ignored: Callable[[str], bool] = lambda path: False, readers: tuple[str, ...] = ()) -> list[FlagUse]:
    """Every flag evaluation in the app's tracked source, in file order: each SDK call whose key resolves, and each call of
    a reader the book names, at the place that calls it."""
    app = Path(app_root)
    parts = parts_of(app)
    texts, constants, everywhere = sources(app, ignored)
    settings: dict[str, set[str]] = {}
    for path, text in texts.items():
        language = language_of(path)
        assert language is not None
        settings.setdefault(part_of(path, parts), set()).update(
            name for name in language.setting.findall(text) if name.endswith(ADDRESS_WORDS) and "LD" in name.split("_"))
    patterns = [(language.call, True) for language in LANGUAGES] + [(reader_call(name), False) for name in readers]
    uses: list[FlagUse] = []
    for path, text in texts.items():
        language = language_of(path)
        assert language is not None
        lines = text.splitlines()
        for at, line in enumerate(lines):
            for pattern, sdk in patterns:
                if sdk and pattern is not language.call:
                    continue
                for call in pattern.finditer(line):
                    key = key_of(call.group(1), constants.get(str(Path(path).parent), {}), everywhere)
                    if key is None:
                        continue
                    part = part_of(path, parts)
                    uses.append(FlagUse(key, path, at + 1, part, ", ".join(sorted(settings.get(part, ()))), compared(lines, at, language, sdk)))
    return uses


def unresolved_calls(app_root: str, ignored: Callable[[str], bool] = lambda path: False, readers: tuple[str, ...] = ()) -> list[str]:
    """The SDK calls whose key no literal or constant gives, while the book names no reader: the app passes the key in
    through a function of its own, and only naming that function finds the flags it reads."""
    if readers:
        return []
    texts, constants, everywhere = sources(Path(app_root), ignored)
    out: list[str] = []
    for path, text in texts.items():
        language = language_of(path)
        assert language is not None
        for at, line in enumerate(text.splitlines()):
            for call in language.call.finditer(line):
                if key_of(call.group(1), constants.get(str(Path(path).parent), {}), everywhere) is None:
                    method = re.search(r"(\w+)\($", line[:call.start(1)].rstrip())
                    out.append(f"{path}:{at + 1}: {method.group(1) if method else 'the call'} takes its key from {call.group(1).strip()}")
    return out


def outside_the_book(service: Service[Any]) -> Callable[[str], bool]:
    """Whether a tracked path is no file of the book's app: under none of its roots, or matched by an ignore pattern."""
    from ostler.book.sources import ignored

    if service.app is None:
        return lambda path: False
    patterns = service.app.ignore
    folders = tuple(f for f in (root.strip("/").removeprefix("./") for root in service.app.roots) if f not in ("", "."))
    return lambda path: ignored(path, patterns) or bool(folders) and not any(path == f or path.startswith(f + "/") for f in folders)


def unnamed_flags(service: Service[Any], app_root: str) -> list[FlagUse]:
    """The flag evaluations whose key the book's dependencies do not name."""
    readers = getattr(service.app, "flag_readers", ())
    keys = {d.key for d in service.dependencies if isinstance(d, Flag)}
    return [use for use in flag_uses(app_root, outside_the_book(service), readers) if use.key not in keys]


def unresolved_flag_calls(service: Service[Any], app_root: str) -> list[str]:
    """The SDK calls of the book's app whose key comes from a variable, while the book names no reader."""
    return unresolved_calls(app_root, outside_the_book(service), getattr(service.app, "flag_readers", ()))


def lines(uses: list[FlagUse]) -> list[str]:
    out = []
    for use in uses:
        setting = use.setting or "no setting found"
        values = ", ".join(use.compared) or "none found"
        out.append(f"- {use.key}: {use.path}:{use.line}, part {use.part}, setting {setting}, compared with {values}")
    return out


def flag_sections(service: Service[Any], app_root: str, flagged: list[FlagUse]) -> list[str]:
    """The flag sections of `book missing`: the flags the code reads that the book does not name, and the SDK calls whose
    key the app passes in."""
    out: list[str] = []
    if flagged:
        out += ["\n## Flags the code reads that the book does not name", *lines(flagged)]
    hidden = unresolved_flag_calls(service, app_root)
    if hidden:
        out += ["\n## Flag evaluations whose key the app passes in", *(f"- {line}" for line in hidden),
                "  name the app's function that passes the key in `App.flag_readers`, so the flags read through it are found"]
    return out
