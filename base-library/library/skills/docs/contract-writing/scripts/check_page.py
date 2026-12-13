#!/usr/bin/env python3
"""Refuse a page that a person cannot approve: flat, thin, unlinked or carrying mechanics."""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from page_rules import (
    ADDRESS,
    CONTEXT,
    CRITERIA,
    DEAD_FILE,
    DEAD_HEADING,
    FENCE,
    FENCED,
    FORMAT_TITLES,
    HEADING,
    ITEM,
    LINK,
    LONG_POINT,
    LONG_POINTER,
    LOOSE_POINTER,
    MACHINE,
    MAX_PARTS,
    MAX_POINTER_WORDS,
    MAX_POINTS,
    MAX_POINT_WORDS,
    MAX_STORY_WORDS,
    MAX_WORDS,
    MECHANIC,
    MECHANICS,
    MECHANIC_TITLE,
    MIN_INTRO_WORDS,
    MIN_TITLE_WORDS,
    MISPLACED,
    NEW_DECISIONS,
    ONE_TITLE,
    OUTSIDE,
    POINTERS,
    ROW,
    RULE_ROW,
    SENTENCE_END,
    STORY,
    STORY_PARTS,
    NO_CHANGE,
    TOO_LONG,
    UNCHANGED,
)


@dataclass
class Section:
    level: int
    title: str
    line: int
    lines: list[tuple[int, str]] = field(default_factory=list)
    children: list[Section] = field(default_factory=list)

    @property
    def is_pointers(self) -> bool:
        return self.title.strip().lower() == POINTERS


@dataclass(frozen=True)
class Finding:
    line: int
    rule: str
    message: str


def _body(text: str) -> list[tuple[int, str]]:
    lines = [line.rstrip() for line in text.splitlines()]
    fenced = lines[:1] == ["---"] and "---" in lines[1:]
    return list(enumerate(lines, 1))[lines.index("---", 1) + 1 if fenced else 0 :]


def parse(text: str) -> tuple[list[Section], list[Finding]]:
    """The page as a tree of sections, and a finding per fenced block met on the way."""
    root = Section(0, "", 0)
    stack = [root]
    flat: list[Section] = []
    findings: list[Finding] = []
    fenced = False
    for number, line in _body(text):
        if FENCE.match(line):
            if not fenced and not stack[-1].is_pointers:
                findings.append(Finding(number, "mechanic", FENCED))
            fenced = not fenced
            continue
        if fenced:
            continue
        match = HEADING.match(line)
        if match:
            section = Section(len(match.group(1)), match.group(2), number)
            while stack[-1].level >= section.level:
                stack.pop()
            stack[-1].children.append(section)
            stack.append(section)
            flat.append(section)
            continue
        stack[-1].lines.append((number, line))
    return flat, findings


def _words(text: str) -> int:
    return len(re.findall(r"[A-Za-zÀ-ÿ0-9][\w'’-]*", LINK.sub(r"\1", text)))


def _points(section: Section) -> list[tuple[int, str]]:
    points: list[tuple[int, str]] = []
    for number, line in section.lines:
        item = ITEM.match(line)
        if item:
            points.append((number, item.group(1)))
        elif RULE_ROW.match(line):
            if points and ROW.match(points[-1][1]):
                points.pop()
        elif ROW.match(line):
            points.append((number, line))
        elif (
            points
            and line.strip()
            and line.startswith((" ", "\t"))
            and not ROW.match(points[-1][1])
        ):
            points[-1] = (points[-1][0], points[-1][1] + " " + line.strip())
    return points


def _intro(section: Section) -> str:
    taken: list[str] = []
    for _, line in section.lines:
        if not line.strip():
            if taken:
                break
            continue
        if ITEM.match(line) or ROW.match(line):
            break
        taken.append(line.strip())
    return " ".join(taken)


def _prose(section: Section) -> str:
    return "\n".join(line for _, line in section.lines)


def _anchor(title: str) -> str:
    kept = re.sub(r"[^\w\- ]", "", LINK.sub(r"\1", title).replace("`", "").lower())
    return kept.strip().replace(" ", "-")


def _dead(target: str, page: Path) -> str | None:
    if OUTSIDE.match(target):
        return None
    path_part, _, anchor = target.partition("#")
    file = (page.parent / path_part).resolve() if path_part else page
    if not file.exists():
        return DEAD_FILE.format(target=target)
    if anchor and file.suffix == ".md" and file.is_file():
        sections, _ = parse(file.read_text(encoding="utf-8"))
        if anchor.lower() not in {_anchor(section.title) for section in sections}:
            return DEAD_HEADING.format(target=target)
    return None


def _mechanics(section: Section) -> list[Finding]:
    found: list[Finding] = []
    for number, line in section.lines:
        bare = ADDRESS.sub("", LINK.sub(r"\1", line))
        for name, pattern in MECHANICS:
            match = pattern.search(bare)
            if match:
                message = MECHANIC.format(name=name, text=match.group(0).strip())
                found.append(Finding(number, "mechanic", message))
    title = ADDRESS.sub("", LINK.sub(r"\1", section.title))
    found.extend(
        Finding(section.line, "mechanic", MECHANIC_TITLE.format(name=name))
        for name, pattern in MECHANICS
        if pattern.search(title)
    )
    return found


def _check_pointers(section: Section, *, is_last: bool) -> list[Finding]:
    found: list[Finding] = []
    if not is_last or section.children:
        found.append(Finding(section.line, "pointers", MISPLACED))
    for number, line in section.lines:
        if not line.strip():
            continue
        item = ITEM.match(line)
        if not item:
            found.append(Finding(number, "pointers", LOOSE_POINTER))
        elif _words(item.group(1)) > MAX_POINTER_WORDS:
            message = LONG_POINTER.format(limit=MAX_POINTER_WORDS)
            found.append(Finding(number, "pointers", message))
    return found


def _long_points(points: list[tuple[int, str]]) -> list[Finding]:
    return [
        Finding(
            number,
            "point",
            LONG_POINT.format(count=_words(text), limit=MAX_POINT_WORDS),
        )
        for number, text in points
        if not ROW.match(text) and _words(text) > MAX_POINT_WORDS
    ]


def _dead_links(section: Section, page: Path) -> list[Finding]:
    messages = [_dead(target, page) for _, target in LINK.findall(_prose(section))]
    return [
        Finding(section.line, "dead-link", message) for message in messages if message
    ]


def _check_story(top: Section, page: Path) -> list[Finding]:
    found = _mechanics(top)
    parts = [part for part in top.children if part.title.strip().lower() not in MACHINE]
    names = tuple(part.title.strip().lower() for part in parts)
    if names != STORY or any(part.children for part in parts):
        return [*found, Finding(top.line, "story", STORY_PARTS)]
    context, criteria, notes = parts
    sentences = len(SENTENCE_END.findall(_intro(context)))
    if _points(context) or sentences < 2 or not LINK.search(_prose(context)):
        found.append(Finding(context.line, "context", CONTEXT))
    points = _points(criteria)
    if not 1 <= len(points) <= MAX_POINTS:
        message = CRITERIA.format(count=len(points), limit=MAX_POINTS)
        found.append(Finding(criteria.line, "criteria", message))
    found.extend(_long_points(points))
    for number, text in points:
        same = UNCHANGED.search(text)
        if same:
            found.append(
                Finding(number, "criteria", NO_CHANGE.format(text=same.group(0)))
            )
    for part in (context, criteria):
        found.extend(_dead_links(part, page))
        found.extend(_mechanics(part))
    found.extend(_check_pointers(notes, is_last=True))
    words = _words(top.title) + sum(
        _words(_prose(part)) for part in (context, criteria)
    )
    if words > MAX_STORY_WORDS:
        move = "Move behaviour to the design page or the book, or split the story."
        message = TOO_LONG.format(count=words, limit=MAX_STORY_WORDS, move=move)
        found.append(Finding(top.line, "size", message))
    return found


def _check_part(section: Section, *, closing: bool, page: Path) -> list[Finding]:
    found: list[Finding] = []
    fixed = section.title.strip().lower() in FORMAT_TITLES
    if _words(section.title) < MIN_TITLE_WORDS and not fixed:
        found.append(
            Finding(
                section.line,
                "title",
                f"the title {section.title!r} is one word. Name the subject and what the part says of it, "
                "so a reader can place it alone.",
            )
        )
    if _words(_intro(section)) < MIN_INTRO_WORDS:
        found.append(
            Finding(
                section.line,
                "intro",
                f"{section.title!r} opens with no paragraph of at least {MIN_INTRO_WORDS} words. "
                "Say who is in what situation before the points.",
            )
        )
    points = _points(section)
    if len(points) > MAX_POINTS:
        found.append(
            Finding(
                points[MAX_POINTS][0],
                "points",
                f"{section.title!r} holds {len(points)} points, over {MAX_POINTS}. "
                "Split the part, or move a group to a child page and link it.",
            )
        )
    found.extend(_long_points(points))
    if len(section.children) > MAX_PARTS:
        found.append(
            Finding(
                section.line,
                "parts",
                f"{section.title!r} holds {len(section.children)} parts, over {MAX_PARTS}. "
                "Move groups to child pages and link each.",
            )
        )
    if closing and points:
        found.append(
            Finding(
                section.line,
                "closing",
                "the last part is the closing. Write it as a paragraph that restates the main point, with no list.",
            )
        )
    links = LINK.findall(_prose(section))
    if (
        not closing
        and not section.children
        and not links
        and section.title.strip().lower() != NEW_DECISIONS
    ):
        found.append(
            Finding(
                section.line,
                "link",
                f"{section.title!r} links no page. Link the page that decided what this part states, "
                "or the child page that details it.",
            )
        )
    found.extend(_dead_links(section, page))
    found.extend(_mechanics(section))
    return found


def check(page: Path) -> list[Finding]:
    """Every reason *page* cannot be approved as written."""
    sections, found = parse(page.read_text(encoding="utf-8"))
    tops = [section for section in sections if section.level == 1]
    if len(tops) != 1 or sections[0].level != 1:
        return [Finding(1, "title", ONE_TITLE)]
    top = tops[0]
    if any(part.title.strip().lower() in STORY for part in top.children):
        found.extend(_check_story(top, page))
        return sorted(found, key=lambda finding: finding.line)
    if _words(top.title) < MIN_TITLE_WORDS:
        found.append(
            Finding(
                top.line,
                "title",
                f"the page title {top.title!r} is one word. Name the subject and what happens to it.",
            )
        )
    if len(SENTENCE_END.findall(_intro(top))) < 2:
        found.append(
            Finding(
                top.line,
                "opening",
                "the page opens with a paragraph of two sentences or more: who meets what today, "
                "what they get, and the parts in order.",
            )
        )
    machine = [section for section in sections if section.title.strip().lower() in MACHINE]
    parts = [section for section in sections if section is not top and section not in machine]
    contract = [section for section in parts if not section.is_pointers]
    own = [section for section in contract if section in top.children]
    if len(own) > MAX_PARTS:
        found.append(
            Finding(
                top.line,
                "parts",
                f"the page holds {len(own)} parts, over {MAX_PARTS}. Move groups to child pages and link each.",
            )
        )
    found.extend(_mechanics(top))
    closing = own[-1] if own else None
    for section in contract:
        found.extend(_check_part(section, closing=section is closing, page=page))
    for section in parts:
        if section.is_pointers:
            found.extend(_check_pointers(section, is_last=section is parts[-1]))
    words = sum(
        _words(section.title) + _words(_prose(section)) for section in [top, *contract]
    )
    if words > MAX_WORDS:
        move = "Move a part to a child page and link it."
        message = TOO_LONG.format(count=words, limit=MAX_WORDS, move=move)
        found.append(Finding(top.line, "size", message))
    return sorted(found, key=lambda finding: finding.line)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pages", nargs="+", type=Path)
    args = parser.parse_args(argv)
    refused = 0
    for page in args.pages:
        findings = check(page)
        refused += bool(findings)
        for finding in findings:
            print(f"{page}:{finding.line}: {finding.rule}: {finding.message}")
        if not findings:
            print(f"{page}: ok")
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
