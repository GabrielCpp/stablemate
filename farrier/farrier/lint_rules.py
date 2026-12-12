"""The rule file a skill names under ``commit_lint:``: its shape, and the proof that each rule catches what it says."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

KEY = "commit_lint"
RULES_DIR = "rules"
ENGINE = "ast-grep"
CLEAN, FOUND = 0, 1
DEADLINE = 60
EXTENSIONS = {
    "bash": "sh", "c": "c", "cpp": "cpp", "csharp": "cs", "css": "css", "dart": "dart", "go": "go",
    "html": "html", "java": "java", "javascript": "js", "json": "json", "kotlin": "kt",
    "python": "py", "ruby": "rb", "rust": "rs", "swift": "swift", "tsx": "tsx",
    "typescript": "ts", "yaml": "yml",
}

Problem = tuple[str, str, str]


class ScanFailed(Exception):
    """The engine could not judge: it refused the rule file or did not answer in time."""


@dataclass(frozen=True)
class Match:
    """One place a rule matched."""

    rule: str
    file: str
    line: int
    end: int
    message: str
    note: str


def declared(data: dict[str, Any]) -> str | None:
    """The rule file a parsed front matter names, relative to its own folder."""
    value = data.get(KEY)
    return value.strip() if isinstance(value, str) and value.strip() else None


def engine() -> str | None:
    """The ``ast-grep`` that ships beside this farrier, or the one on ``PATH``."""
    return shutil.which(ENGINE, path=str(Path(sys.executable).parent)) or shutil.which(ENGINE)


def languages(rule: dict[str, Any]) -> list[str]:
    """The languages a rule is written for: ``language:`` holds one name or a list of them."""
    stated = rule.get("language")
    return [str(name) for name in stated] if isinstance(stated, list) else [str(stated or "")]


def _engine_rules(rules: Path) -> str:
    try:
        loaded = [rule for rule in yaml.safe_load_all(rules.read_text(encoding="utf-8")) if isinstance(rule, dict)]
    except (OSError, yaml.YAMLError) as exc:
        raise ScanFailed(f"{rules} cannot be read as rules: {exc}") from exc
    return yaml.safe_dump_all(
        [
            {**{key: value for key, value in rule.items() if key != "metadata"}, "language": language}
            for rule in loaded
            for language in languages(rule)
        ],
        sort_keys=False,
    )


def scan(tool: str, rules: Path, root: Path, targets: list[str]) -> list[Match]:
    """Every place a rule of *rules* matches under *targets*, read from *root*."""
    try:
        run = subprocess.run(
            [tool, "scan", "--inline-rules", _engine_rules(rules), "--json=stream", *targets],
            cwd=root, capture_output=True, text=True, check=False, timeout=DEADLINE,
        )
    except subprocess.TimeoutExpired as exc:
        raise ScanFailed(f"{ENGINE} gave no answer on {rules} within {DEADLINE} seconds") from exc
    if run.returncode not in (CLEAN, FOUND):
        raise ScanFailed(run.stderr.strip() or f"{ENGINE} exited {run.returncode} on {rules}")
    found = [json.loads(line) for line in run.stdout.splitlines() if line.strip()]
    return [
        Match(
            rule=str(match["ruleId"]),
            file=Path(match["file"]).as_posix(),
            line=int(match["range"]["start"]["line"]) + 1,
            end=int(match["range"]["end"]["line"]) + 1,
            message=str(match.get("message") or ""),
            note=str(match.get("note") or ""),
        )
        for match in found
    ]


def _examples(rule: dict[str, Any], side: str) -> list[str]:
    metadata = rule.get("metadata")
    listed = metadata.get(side) if isinstance(metadata, dict) else None
    return [text for text in listed if isinstance(text, str) and text.strip()] if isinstance(listed, list) else []


def _example_path(rule: dict[str, Any], language: str) -> str | None:
    metadata = rule.get("metadata")
    stated = metadata.get("path") if isinstance(metadata, dict) else None
    extension = EXTENSIONS.get(language.lower())
    if isinstance(stated, str) and stated.strip():
        path = Path(stated.strip())
        return str(path.with_suffix(f".{extension}")) if extension and len(languages(rule)) > 1 else str(path)
    return f"example.{extension}" if extension else None


def _shape_problems(rules: list[Any]) -> list[Problem]:
    out: list[Problem] = []
    seen: set[str] = set()
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict) or not isinstance(rule.get("id"), str):
            out.append(("error", "lint-rule-no-id", f"rule {index + 1} has no `id:`, the name a finding carries."))
            continue
        name = rule["id"]
        if name in seen:
            out.append(("error", "lint-rule-duplicate", f"two rules are named `{name}`, so a finding cannot say which one fired."))
        seen.add(name)
        if not str(rule.get("message") or "").strip():
            out.append(("error", "lint-rule-no-message", f"`{name}` has no `message:`, the one line that tells the committer what to fix."))
        if not _examples(rule, "bad") or not _examples(rule, "good"):
            out.append((
                "error", "lint-rule-no-example",
                f"`{name}` needs `metadata.bad` and `metadata.good`, each a list of code. The bad code proves "
                "the rule catches the defect and the good code proves it lets the fix through.",
            ))
        elif any(_example_path(rule, language) is None for language in languages(rule)):
            out.append((
                "error", "lint-rule-no-path",
                f"`{name}` needs `metadata.path`, the file its examples are written to, because farrier "
                f"knows no file extension for `language: {rule.get('language')}`.",
            ))
    return out


def _proof_problems(tool: str, rules_file: Path, rules: list[dict[str, Any]]) -> list[Problem]:
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        cases: list[tuple[str, str, str]] = []
        for rule in rules:
            for side, language in ((side, language) for side in ("bad", "good") for language in languages(rule)):
                for text in _examples(rule, side):
                    folder = f"case{len(cases)}"
                    target = root / folder / str(_example_path(rule, language))
                    target.parent.mkdir(parents=True, exist_ok=True)
                    _ = target.write_text(text, encoding="utf-8")
                    cases.append((folder, rule["id"], side))
        try:
            matches = scan(tool, rules_file, root, ["."])
        except ScanFailed as exc:
            return [("error", "lint-rules-refused", f"`{ENGINE}` refuses the rule file:\n{exc}")]
    fired = {(Path(match.file).parts[0], match.rule) for match in matches}
    out: list[Problem] = []
    for folder, name, side in cases:
        number = 1 + sum(1 for other in cases[: cases.index((folder, name, side))] if other[1:] == (name, side))
        if side == "bad" and (folder, name) not in fired:
            out.append(("error", "lint-rule-misses", f"`{name}` does not match bad example {number} of its own."))
        if side == "good" and (folder, name) in fired:
            out.append(("error", "lint-rule-overreaches", f"`{name}` matches good example {number} of its own."))
    return out


def findings(data: dict[str, Any], source_dir: Path) -> list[Problem]:
    """``(level, code, message)`` for every problem with a source's ``commit_lint:`` rule file."""
    if data.get(KEY) is None:
        return []
    run = declared(data)
    if run is None:
        return [("error", "lint-not-a-path", f"`{KEY}:` must name one rule file, such as `{RULES_DIR}/lint.yml`.")]
    path = Path(run)
    if path.is_absolute() or ".." in path.parts or path.parts[0] != RULES_DIR or len(path.parts) == 1:
        return [(
            "error", "lint-outside-rules",
            f"`{KEY}: {run}` must sit under the skill's own `{RULES_DIR}/` folder, the only place "
            "farrier installs a rule file from.",
        )]
    if not (source_dir / path).is_file():
        return [("error", "lint-rules-missing", f"`{KEY}: {run}` is not a file in this skill, so every commit would stop on it.")]
    try:
        rules = [rule for rule in yaml.safe_load_all((source_dir / path).read_text(encoding="utf-8")) if rule is not None]
    except yaml.YAMLError as exc:
        return [("error", "lint-rules-not-yaml", f"`{run}` is not YAML: {exc}")]
    if not rules:
        return [("error", "lint-rules-empty", f"`{run}` holds no rule, so the skill lints nothing.")]
    problems = _shape_problems(rules)
    if problems:
        return problems
    tool = engine()
    if tool is None:
        return [("warning", "lint-unproven", f"`{ENGINE}` is not installed, so the examples of `{run}` were not run.")]
    return _proof_problems(tool, source_dir / path, rules)
