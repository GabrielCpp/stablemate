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

GO_CALL = re.compile(r"\.(?:String|Bool|Int|Float64|JSON)Variation(?:Detail)?(?:Ctx)?\(\s*(?:ctx\s*,\s*)?([^,()]+)\s*,")
GO_ASSIGN = re.compile(r"(\w+)\s*(?:,\s*\w+\s*)?:?=\s*[\w.]+\.(?:String|Bool|Int|Float64|JSON)Variation")
GO_CONST = re.compile(r'^\s*(?:const\s+)?(\w+)\s*(?:string\s*)?=\s*"([^"]+)"', re.M)
GO_SETTING = re.compile(r'os\.(?:Getenv|LookupEnv)\("(\w+)"\)')
TS_CALL = re.compile(r"\.variation(?:Detail)?\(\s*([^,()]+)\s*,")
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


def key_of(expression: str, constants: dict[str, str]) -> str | None:
    literal = LITERAL.fullmatch(expression.strip())
    if literal:
        return literal.group(1)
    return constants.get(expression.strip().rsplit(".", 1)[-1])


def compared(lines: list[str], at: int, language: Language) -> tuple[str, ...]:
    """The literals the code compares the evaluation with, and the default it passes, from the call to the end of its
    block."""
    found: list[str] = []
    call = lines[at]
    arguments = call_arguments(call, call.find("Variation(") if language is GO else call.find("variation("))
    default = LITERAL.fullmatch(arguments[-1].strip()) if len(arguments) > 1 else None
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


def flag_uses(app_root: str, ignored: Callable[[str], bool] = lambda path: False) -> list[FlagUse]:
    """Every flag evaluation in the app's tracked source, in file order."""
    app = Path(app_root)
    parts = parts_of(app)
    files = [path for path in tracked(app) if not ignored(path)]
    texts = {path: (app / path).read_text(encoding="utf-8", errors="replace") for path in files}
    constants: dict[str, dict[str, str]] = {}
    settings: dict[str, set[str]] = {}
    for path, text in texts.items():
        language = language_of(path)
        assert language is not None
        folder = str(Path(path).parent)
        constants.setdefault(folder, {}).update(dict(language.const.findall(text)))
        settings.setdefault(part_of(path, parts), set()).update(
            name for name in language.setting.findall(text) if name.endswith(ADDRESS_WORDS) and "LD" in name.split("_"))
    uses: list[FlagUse] = []
    for path, text in texts.items():
        language = language_of(path)
        assert language is not None
        lines = text.splitlines()
        for at, line in enumerate(lines):
            for call in language.call.finditer(line):
                key = key_of(call.group(1), constants.get(str(Path(path).parent), {}))
                if key is None:
                    continue
                part = part_of(path, parts)
                uses.append(FlagUse(key, path, at + 1, part, ", ".join(sorted(settings.get(part, ()))), compared(lines, at, language)))
    return uses


def unnamed_flags(service: Service[Any], app_root: str) -> list[FlagUse]:
    """The flag evaluations whose key the book's dependencies do not name."""
    from ostler.book.sources import ignored

    patterns = service.app.ignore if service.app is not None else ()
    keys = {d.key for d in service.dependencies if isinstance(d, Flag)}
    return [use for use in flag_uses(app_root, lambda path: ignored(path, patterns)) if use.key not in keys]


def lines(uses: list[FlagUse]) -> list[str]:
    out = []
    for use in uses:
        setting = use.setting or "no setting found"
        values = ", ".join(use.compared) or "none found"
        out.append(f"- {use.key}: {use.path}:{use.line}, part {use.part}, setting {setting}, compared with {values}")
    return out
