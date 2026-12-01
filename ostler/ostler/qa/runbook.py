"""The plan a person reads, `qa-plan.md`, held to the steps the plan's code runs."""

from __future__ import annotations

import ast
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

RUNBOOK_FILE = "qa-plan.md"

_HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
_STEP = re.compile(r"^(\d+)\)\s+(.*\S)\s*$")
_VERDICT = re.compile(r"^\W*Verdict\W*:", re.IGNORECASE)
_FENCE = re.compile(r"^\s*(```|~~~)")


def step_labels(source: str) -> dict[str, list[str | None]]:
    """Each scenario id with the label of every `qa.step` it opens, `None` for a label computed at run time."""
    tree = ast.parse(source)
    functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}

    def labels(name: str, seen: set[str]) -> list[str | None]:
        found: list[tuple[int, list[str | None]]] = []
        for node in ast.walk(functions[name]):
            if not isinstance(node, ast.Call):
                continue
            if isinstance(node.func, ast.Attribute) and node.func.attr == "step":
                first = node.args[0] if node.args else None
                literal = first.value if isinstance(first, ast.Constant) and isinstance(first.value, str) else None
                found.append((node.lineno, [literal]))
            elif isinstance(node.func, ast.Name) and node.func.id in functions and node.func.id not in seen:
                found.append((node.lineno, labels(node.func.id, seen | {node.func.id})))
        return [label for _, group in sorted(found, key=lambda item: item[0]) for label in group]

    return {
        scenario_id: labels(name, {name})
        for name, node in functions.items()
        if (scenario_id := _scenario_id(node)) is not None
    }


def _scenario_id(node: ast.FunctionDef) -> str | None:
    for decorator in node.decorator_list:
        call = decorator if isinstance(decorator, ast.Call) else None
        target = call.func if call is not None else decorator
        name = target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", "")
        if name != "scenario":
            continue
        for keyword in call.keywords if call is not None else []:
            if keyword.arg == "id" and isinstance(keyword.value, ast.Constant):
                return str(keyword.value.value)
        return node.name.replace("_", "-")
    return None


def _lines(text: str) -> list[str]:
    """The runbook's lines with fenced blocks blanked, so a `#` inside a command is no heading."""
    kept: list[str] = []
    fenced = False
    for line in text.splitlines():
        if _FENCE.match(line):
            fenced = not fenced
            kept.append("")
            continue
        kept.append("" if fenced else line)
    return kept


def _sections(lines: list[str], scenario_ids: list[str]) -> dict[str, list[str]]:
    """The lines under each scenario's heading, up to the next heading of its level or above."""
    sections: dict[str, list[str]] = {}
    current: tuple[str, int] | None = None
    for line in lines:
        heading = _HEADING.match(line)
        if heading is not None:
            level, title = len(heading.group(1)), heading.group(2)
            named = next((item for item in scenario_ids if f"`{item}`" in title), None)
            if named is not None:
                current = (named, level)
                sections.setdefault(named, [])
                continue
            if current is not None and level <= current[1]:
                current = None
        if current is not None:
            sections[current[0]].append(line)
    return sections


def _steps(section: list[str]) -> list[tuple[int, str, bool]]:
    """Each numbered step heading of a section: its number, its title and whether a verdict rule follows it."""
    steps: list[tuple[int, str, bool]] = []
    for line in section:
        heading = _HEADING.match(line)
        if heading is not None:
            step = _STEP.match(heading.group(2))
            if step is not None:
                steps.append((int(step.group(1)), step.group(2), False))
            continue
        if steps and _VERDICT.match(line):
            number, title, _ = steps[-1]
            steps[-1] = (number, title, True)
    return steps


def runbook_problems(spec_dir: Path, plan_source: str) -> list[str]:
    """What stops a person from following `qa-plan.md` against the plan beside it, or nothing when no runbook exists."""
    path = spec_dir / RUNBOOK_FILE
    if not path.is_file():
        return []
    lines = _lines(path.read_text(encoding="utf-8"))
    planned = step_labels(plan_source)
    problems: list[str] = []
    if any(line.lstrip().startswith("|") for line in lines):
        problems.append(f"{RUNBOOK_FILE} holds a table; write each step as a numbered heading with sentences under it")
    sections = _sections(lines, list(planned))
    for scenario_id, labels in planned.items():
        if scenario_id not in sections:
            problems.append(
                f"{RUNBOOK_FILE} has no section for scenario `{scenario_id}`; add a heading that names it in backticks"
            )
            continue
        problems.extend(_scenario_problems(scenario_id, labels, _steps(sections[scenario_id])))
    return problems


def _scenario_problems(scenario_id: str, labels: list[str | None], steps: list[tuple[int, str, bool]]) -> list[str]:
    where = f"{RUNBOOK_FILE}, scenario `{scenario_id}`"
    if not steps:
        return [f"{where}: no numbered step; write each step as a heading of the form `### 1) what the tester does`"]
    problems: list[str] = []
    numbers = [number for number, _, _ in steps]
    if numbers != list(range(1, len(steps) + 1)):
        problems.append(f"{where}: steps are numbered {numbers}; number them 1 to {len(steps)} in the order they run")
    problems.extend(
        f"{where}, step {number}) {title}: no `Verdict:` line says what makes the step pass"
        for number, title, judged in steps
        if not judged
    )
    titles = [title for _, title, _ in steps]
    literal = [label for label in labels if label is not None]
    if len(literal) < len(labels):
        if len(titles) != len(labels):
            problems.append(f"{where}: {len(titles)} steps written, the plan runs {len(labels)}")
        return problems
    problems.extend(
        f"{where}: the plan runs the step {label!r} and the runbook has no step with that heading"
        for label in literal
        if label not in titles
    )
    if literal:
        problems.extend(
            f"{where}, step {number}) {title}: the plan opens no `qa.step` with that label"
            for number, title, _ in steps
            if title not in literal
        )
    return problems


def _words(section: list[str]) -> dict[str, dict[str, str]]:
    """Each step title of a section with what the tester does and the rule that makes it pass, as written."""
    words: dict[str, dict[str, str]] = {}
    current: dict[str, str] | None = None
    for line in section:
        heading = _HEADING.match(line)
        if heading is not None:
            step = _STEP.match(heading.group(2))
            current = words.setdefault(step.group(2), {"does": "", "verdict": ""}) if step is not None else None
            continue
        if current is None or not line.strip():
            continue
        if _VERDICT.match(line):
            current["verdict"] = line.split(":", 1)[1].strip()
        else:
            key = "verdict" if current["verdict"] else "does"
            current[key] = f"{current[key]} {line.strip()}".strip()
    return words


def attach_plan(spec_dir: Path, scenarios: list[dict[str, Any]]) -> None:
    """Give each step that ran the sentences `qa-plan.md` wrote for it, so the report shows both together."""
    path = spec_dir / RUNBOOK_FILE
    if not path.is_file():
        return
    sections = _sections(_lines(path.read_text(encoding="utf-8")), [str(scenario["id"]) for scenario in scenarios])
    for scenario in scenarios:
        words = _words(sections.get(str(scenario["id"]), []))
        for step in scenario["steps"]:
            step["planned"] = words.get(str(step["label"]))


def planned_lines(step: Mapping[str, Any], indent: str = "   ") -> list[str]:
    """What the plan said of a step, and a warning when it promised a check and none ran inside the step."""
    planned = step.get("planned")
    if not planned:
        return []
    lines = [f"{indent}- 📋 plan: {planned['does']}"] if planned["does"] else []
    rule = str(planned["verdict"])
    if rule:
        lines.append(f"{indent}- 📋 verdict rule: {rule}")
    if rule and not rule.lower().startswith("no check") and not step["asserts"]:
        lines.append(f"{indent}- ⚠ the plan gives this step a pass rule and no check ran inside it")
    return lines
