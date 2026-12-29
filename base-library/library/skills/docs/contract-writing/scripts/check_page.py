#!/usr/bin/env python3
"""Refuse a page that a person cannot approve: flat, thin, unlinked or carrying mechanics."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path

import page_rules as r


@dataclass
class Section:
    level: int
    title: str
    line: int
    lines: list[tuple[int, str]] = field(default_factory=list)
    children: list[Section] = field(default_factory=list)

    @property
    def is_pointers(self) -> bool:
        return self.title.strip().lower() == r.POINTERS

    @property
    def is_machine(self) -> bool:
        return self.title.strip().lower() in r.MACHINE

    @property
    def is_production_readiness(self) -> bool:
        return self.title.strip().lower().startswith(r.PRODUCTION_READINESS)


@dataclass(frozen=True)
class Finding:
    line: int
    rule: str
    message: str


def parse(text: str) -> tuple[list[Section], list[Finding]]:
    """The page as a tree of sections, and a finding per fenced block met on the way."""
    _, body = r.split_frontmatter(text)
    root = Section(0, "", 0)
    stack = [root]
    flat: list[Section] = []
    findings: list[Finding] = []
    fenced = False
    for number, line in body:
        if r.FENCE.match(line):
            in_exempt = any(s.is_pointers or s.is_machine for s in stack)
            if not fenced and not in_exempt:
                findings.append(Finding(number, "mechanic", r.FENCED))
            fenced = not fenced
            continue
        if fenced:
            continue
        match = r.HEADING.match(line)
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


def _points(section: Section) -> list[tuple[int, str]]:
    points: list[tuple[int, str]] = []
    for number, line in section.lines:
        item = r.ITEM.match(line)
        if item:
            points.append((number, item.group(1)))
        elif r.RULE_ROW.match(line):
            if points and r.ROW.match(points[-1][1]):
                points.pop()
        elif r.ROW.match(line):
            points.append((number, line))
        elif points and line.strip() and line.startswith((" ", "\t")) and not r.ROW.match(points[-1][1]):
            points[-1] = (points[-1][0], points[-1][1] + " " + line.strip())
    return points


def _intro(section: Section) -> str:
    taken: list[str] = []
    for _, line in section.lines:
        if not line.strip():
            if taken:
                break
            continue
        if r.ITEM.match(line) or r.ROW.match(line):
            break
        taken.append(line.strip())
    return " ".join(taken)


def _prose(section: Section) -> str:
    return "\n".join(line for _, line in section.lines)


def _walk(section: Section) -> list[Section]:
    out = [section]
    for child in section.children:
        out.extend(_walk(child))
    return out


def _dead(target: str, page: Path) -> str | None:
    if r.OUTSIDE.match(target):
        return None
    path_part, _, anchor = target.partition("#")
    file = (page.parent / path_part).resolve() if path_part else page
    if not file.exists():
        return r.DEAD_FILE.format(target=target)
    if anchor and file.suffix == ".md" and file.is_file():
        sections, _ = parse(file.read_text(encoding="utf-8"))
        anchors = {a for section in sections for a in r.heading_anchors(section.title)}
        if anchor.lower() not in anchors:
            return r.DEAD_HEADING.format(target=target)
    return None


def _mechanics(section: Section) -> list[Finding]:
    found: list[Finding] = []
    for number, line in section.lines:
        bare = r.ADDRESS.sub("", r.LINK.sub(r"\1", line))
        for name, pattern in r.MECHANICS:
            if match := pattern.search(bare):
                found.append(Finding(number, "mechanic", r.MECHANIC.format(name=name, text=match.group(0).strip())))
    title = r.ADDRESS.sub("", r.LINK.sub(r"\1", section.title))
    found.extend(
        Finding(section.line, "mechanic", r.MECHANIC_TITLE.format(name=name))
        for name, pattern in r.MECHANICS
        if pattern.search(title)
    )
    return found


def _check_pointers(section: Section, *, is_last: bool) -> list[Finding]:
    found: list[Finding] = []
    if not is_last or section.children:
        found.append(Finding(section.line, "pointers", r.MISPLACED))
    for number, line in section.lines:
        if not line.strip():
            continue
        item = r.ITEM.match(line)
        if not item:
            found.append(Finding(number, "pointers", r.LOOSE_POINTER))
        elif r.words(item.group(1)) > r.MAX_POINTER_WORDS:
            found.append(Finding(number, "pointers", r.LONG_POINTER.format(limit=r.MAX_POINTER_WORDS)))
    return found


def _long_points(points: list[tuple[int, str]]) -> list[Finding]:
    return [
        Finding(number, "point", r.LONG_POINT.format(count=r.words(text), limit=r.MAX_POINT_WORDS))
        for number, text in points
        if not r.ROW.match(text) and r.words(text) > r.MAX_POINT_WORDS
    ]


def _dead_links(section: Section, page: Path) -> list[Finding]:
    messages = [_dead(target, page) for _, target in r.LINK.findall(_prose(section))]
    return [Finding(section.line, "dead-link", msg) for msg in messages if msg]


def _is_manual(top: Section, page: Path) -> bool:
    return "manuals" in page.resolve().parent.parts or any(
        r.UC_HEADING.match(c.title.strip()) for c in top.children
    )


def _check_manual(top: Section, page: Path) -> list[Finding]:
    found = _dead_links(top, page)
    seen_codes: set[str] = set()
    if not top.children:
        found.append(Finding(top.line, "manual", r.TARGET_NO_SECTIONS))
    for section in _walk(top)[1:]:
        found.extend(_dead_links(section, page))
        title = section.title.strip()
        if title.lower() == r.OPEN_DECISIONS:
            found.append(Finding(section.line, "open-decisions", r.OPEN_DECISIONS_MSG))
            continue
        uc = r.UC_HEADING.match(title)
        if not uc:
            continue
        code = uc.group(1)
        if code.lower() in seen_codes:
            found.append(Finding(section.line, "manual", r.DUPLICATE_UC.format(code=code)))
        seen_codes.add(code.lower())
        if r.REMOVE_TAG.search(title):
            if not _prose(section).strip():
                found.append(Finding(section.line, "manual", r.REMOVE_NO_REASON.format(title=title)))
        elif not _points(section):
            found.append(Finding(section.line, "manual", r.MANUAL_NO_STEPS.format(code=code)))
    return found


def _check_target_doc(top: Section, page: Path, *, kind: str) -> list[Finding]:
    found = _dead_links(top, page)
    parts = [s for s in top.children if not s.is_machine]
    delivery = [s for s in parts if not s.is_pointers and not s.is_production_readiness]
    if not delivery:
        found.append(Finding(top.line, "target", r.TARGET_NO_SECTIONS))
    if len(delivery) > r.MAX_PARTS:
        found.append(Finding(top.line, "parts", r.TOO_MANY_PARTS.format(subject="the page", count=len(delivery), limit=r.MAX_PARTS)))
    walked_content: list[Section] = []
    for section in parts:
        title = section.title.strip()
        if section.is_pointers:
            found.extend(_dead_links(section, page))
            found.extend(_check_pointers(section, is_last=section is parts[-1]))
            continue
        if title.lower() == r.OPEN_DECISIONS:
            found.append(Finding(section.line, "open-decisions", r.OPEN_DECISIONS_MSG))
            continue
        if r.REMOVE_TAG.search(title):
            found.extend(_dead_links(section, page))
            if not _prose(section).strip():
                found.append(Finding(section.line, "target", r.REMOVE_NO_REASON.format(title=title)))
            walked_content.append(section)
            continue
        if not _prose(section).strip() and not section.children:
            found.append(Finding(section.line, "target", r.EMPTY_TARGET_SECTION.format(title=title)))
            continue
        for sub in _walk(section):
            if sub.is_machine or sub.is_pointers:
                continue
            walked_content.append(sub)
            found.extend(_dead_links(sub, page))
            sub_title = sub.title.strip()
            if sub_title.lower() == r.OPEN_DECISIONS:
                found.append(Finding(sub.line, "open-decisions", r.OPEN_DECISIONS_MSG))
                continue
            sub_children = [c for c in sub.children if not c.is_machine and not c.is_pointers]
            if len(sub_children) > r.MAX_PARTS:
                found.append(Finding(sub.line, "parts", r.TOO_MANY_PARTS.format(subject=repr(sub_title), count=len(sub_children), limit=r.MAX_PARTS)))
            points = _points(sub)
            if len(points) > r.MAX_POINTS:
                found.append(Finding(points[r.MAX_POINTS][0], "points", r.TOO_MANY_POINTS.format(title=sub_title, count=len(points), limit=r.MAX_POINTS)))
            found.extend(_long_points(points))
    words = sum(r.words(s.title) + r.words(_prose(s)) for s in [top, *walked_content])
    if words > r.MAX_WORDS:
        found.append(Finding(top.line, "size", r.TOO_LONG.format(count=words, limit=r.MAX_WORDS, move=r.SPLIT_TARGET[kind])))
    return found


def _check_story(top: Section, page: Path) -> list[Finding]:
    found = _mechanics(top)
    parts = [part for part in top.children if not part.is_machine]
    names = tuple(part.title.strip().lower() for part in parts)
    if names != r.STORY or any(part.children for part in parts):
        return [*found, Finding(top.line, "story", r.STORY_PARTS)]
    context, criteria, notes = parts
    sentences = len(r.SENTENCE_END.findall(_intro(context)))
    if _points(context) or sentences < 2 or not r.LINK.search(_prose(context)):
        found.append(Finding(context.line, "context", r.CONTEXT))
    points = _points(criteria)
    if not 1 <= len(points) <= r.MAX_POINTS:
        found.append(Finding(criteria.line, "criteria", r.CRITERIA.format(count=len(points), limit=r.MAX_POINTS)))
    found.extend(_long_points(points))
    for number, text in points:
        if same := r.UNCHANGED.search(text):
            found.append(Finding(number, "criteria", r.NO_CHANGE.format(text=same.group(0))))
    for part in (context, criteria):
        found.extend(_dead_links(part, page))
        found.extend(_mechanics(part))
    found.extend(_check_pointers(notes, is_last=True))
    words = r.words(top.title) + sum(r.words(_prose(part)) for part in (context, criteria))
    if words > r.MAX_STORY_WORDS:
        move = "Move behaviour to the design page or the book, or split the story."
        found.append(Finding(top.line, "size", r.TOO_LONG.format(count=words, limit=r.MAX_STORY_WORDS, move=move)))
    return found


def _check_part(
    section: Section,
    *,
    closing: bool,
    page: Path,
    technical: bool = False,
    milestone: bool = False,
    target_milestone: bool = False,
) -> list[Finding]:
    found: list[Finding] = []
    lower = section.title.strip().lower()
    if lower == r.OPEN_DECISIONS:
        found.append(Finding(section.line, "open-decisions", r.OPEN_DECISIONS_MSG))
    fixed = lower in r.FORMAT_TITLES
    if r.words(section.title) < r.MIN_TITLE_WORDS and not fixed:
        found.append(Finding(section.line, "title", r.PART_TITLE.format(title=section.title)))
    points = _points(section)
    allow_list_only = (technical or target_milestone) and fixed and bool(points)
    if r.words(_intro(section)) < r.MIN_INTRO_WORDS and not allow_list_only:
        found.append(Finding(section.line, "intro", r.INTRO.format(title=section.title, limit=r.MIN_INTRO_WORDS)))
    if len(points) > r.MAX_POINTS:
        found.append(
            Finding(points[r.MAX_POINTS][0], "points", r.TOO_MANY_POINTS.format(title=section.title, count=len(points), limit=r.MAX_POINTS))
        )
    found.extend(_long_points(points))
    if len(section.children) > r.MAX_PARTS:
        found.append(
            Finding(section.line, "parts", r.TOO_MANY_PARTS.format(subject=repr(section.title), count=len(section.children), limit=r.MAX_PARTS))
        )
    allow_closing_list = technical or (milestone and lower in r.MILESTONE_LIST_CLOSINGS)
    if closing and points and not allow_closing_list:
        found.append(Finding(section.line, "closing", r.CLOSING))
    links = r.LINK.findall(_prose(section))
    skip_link = technical or (target_milestone and fixed) or lower == r.NEW_DECISIONS
    if not closing and not section.children and not links and not skip_link:
        found.append(Finding(section.line, "link", r.NO_LINK.format(title=section.title)))
    found.extend(_dead_links(section, page))
    if not technical:
        found.extend(_mechanics(section))
    return found


def check(page: Path) -> list[Finding]:
    """Every reason *page* cannot be approved as written."""
    page = page.resolve()
    text = page.read_text(encoding="utf-8")
    meta, _ = r.split_frontmatter(text)
    sections, found = parse(text)
    tops = [section for section in sections if section.level == 1]
    if len(tops) != 1 or sections[0].level != 1:
        return [Finding(1, "title", r.ONE_TITLE)]
    top = tops[0]
    if any(part.title.strip().lower() in r.STORY for part in top.children):
        return sorted([*found, *_check_story(top, page)], key=lambda f: f.line)
    if _is_manual(top, page):
        return sorted(_check_manual(top, page), key=lambda f: f.line)
    if kind := r.target_doc_kind(page):
        return sorted(_check_target_doc(top, page, kind=kind), key=lambda f: f.line)
    is_technical = meta.get("kind", "").lower() == "technical"
    is_milestone = meta.get("type", "").lower() == "milestone"
    is_target_milestone = is_milestone and (page.parent / "target").is_dir()
    if is_technical:
        found = [f for f in found if f.rule != "mechanic"]
    if r.words(top.title) < r.MIN_TITLE_WORDS:
        found.append(Finding(top.line, "title", r.PAGE_TITLE.format(title=top.title)))
    if len(r.SENTENCE_END.findall(_intro(top))) < 2 and not is_milestone:
        found.append(Finding(top.line, "opening", r.OPENING))
    machine = {id(sub) for s in sections if s.is_machine for sub in _walk(s)}
    parts = [s for s in sections if s is not top and id(s) not in machine]
    contract = [s for s in parts if not s.is_pointers]
    own = [s for s in contract if s in top.children]
    if len(own) > r.MAX_PARTS:
        found.append(Finding(top.line, "parts", r.TOO_MANY_PARTS.format(subject="the page", count=len(own), limit=r.MAX_PARTS)))
    if not is_technical:
        found.extend(_mechanics(top))
    closing = own[-1] if own else None
    for section in contract:
        found.extend(
            _check_part(
                section,
                closing=section is closing,
                page=page,
                technical=is_technical,
                milestone=is_milestone,
                target_milestone=is_target_milestone,
            )
        )
    for section in parts:
        if section.is_pointers:
            found.extend(_check_pointers(section, is_last=section is parts[-1]))
    words = sum(r.words(s.title) + r.words(_prose(s)) for s in [top, *contract])
    if words > r.MAX_WORDS:
        found.append(
            Finding(top.line, "size", r.TOO_LONG.format(count=words, limit=r.MAX_WORDS, move="Move a part to a child page and link it."))
        )
    return sorted(found, key=lambda f: f.line)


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
