#!/usr/bin/env python3
"""Refuse a page that a person cannot approve: flat, thin, unlinked or carrying mechanics."""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

MAX_WORDS = 900
MAX_PARTS = 7
MAX_POINTS = 7
MAX_POINT_WORDS = 30
MAX_POINTER_WORDS = 25
MIN_INTRO_WORDS = 10
MIN_TITLE_WORDS = 2
POINTERS = "pointers"
NEW_DECISIONS = "new decisions"
FENCED = "a fenced block is code. Move it to the skill or the code it shows."
MISPLACED = "Pointers is the last section of the page and holds no section of its own."
ONE_TITLE = "the page starts with one title line, a single top heading."

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")
ROW = re.compile(r"^\s*\|.*\|\s*$")
RULE_ROW = re.compile(r"^\s*\|[\s:|-]+\|\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")
LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
ADDRESS = re.compile(r"\b[a-z][a-z0-9+.-]*://\S+", re.IGNORECASE)
OUTSIDE = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)
SENTENCE_END = re.compile(r"[.!?](?:\s|$)")

MECHANICS = (
    ("a code span", re.compile(r"`[^`]+`")),
    (
        "a file name",
        re.compile(
            r"\b[\w-]+\.(?:py|ts|tsx|js|jsx|md|json|ya?ml|toml|sql|sh|go|rs|kt|swift|html|css)\b"
        ),
    ),
    (
        "a code identifier",
        re.compile(
            r"\b[a-z0-9]+_[a-z0-9_]+\b|\b[A-Z0-9]+_[A-Z0-9_]+\b|\b[a-z]+[A-Z][A-Za-z]*\b|\w::\w|\w\(\)"
        ),
    ),
    (
        "a protocol or format name",
        re.compile(
            r"\b(?:https?|grpc|json|xml|yaml|sql|graphql|websockets?|tcp|udp|oauth|jwt|cors|csrf|"
            r"endpoints?|payloads?|status codes?|stack traces?|middleware|webhooks?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "a protocol status number",
        re.compile(
            r"\b(?:status|code|error|returns?|answers?|responds?(?: with)?)\s+(?:a\s+|an\s+)?[1-5]\d\d\b"
            r"|\b[1-5]\d\d\s+(?:status|response|error)\b",
            re.IGNORECASE,
        ),
    ),
    ("a protocol or format name", re.compile(r"\bREST\b")),
    ("a machine timing", re.compile(r"\b\d+\s?ms\b|\bmilliseconds?\b", re.IGNORECASE)),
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
    lines = text.splitlines()
    start = 0
    if lines and lines[0].strip() == "---":
        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                start = index + 1
                break
    return [(number + 1, line) for number, line in enumerate(lines) if number >= start]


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
        return f"the link to {target} leads to no file."
    if anchor and file.suffix == ".md" and file.is_file():
        sections, _ = parse(file.read_text(encoding="utf-8"))
        if anchor.lower() not in {_anchor(section.title) for section in sections}:
            return f"the link to {target} names a heading its file does not hold."
    return None


def _mechanics(section: Section) -> list[Finding]:
    found: list[Finding] = []
    for number, line in section.lines:
        bare = ADDRESS.sub("", LINK.sub(r"\1", line))
        for name, pattern in MECHANICS:
            match = pattern.search(bare)
            if match:
                found.append(
                    Finding(
                        number,
                        "mechanic",
                        f"{name} ({match.group(0).strip()!r}) sits in the contract. Say what the person "
                        "observes, and send the mechanic to its shared skill or to Pointers.",
                    )
                )
    title = ADDRESS.sub("", LINK.sub(r"\1", section.title))
    found.extend(
        Finding(
            section.line,
            "mechanic",
            f"the title holds {name}. Name the subject in the reader's words.",
        )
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
            found.append(
                Finding(
                    number,
                    "pointers",
                    "Pointers holds list lines only. A sentence of contract goes in a part above.",
                )
            )
        elif _words(item.group(1)) > MAX_POINTER_WORDS:
            found.append(
                Finding(
                    number,
                    "pointers",
                    f"a pointer is a place and a few words, at most {MAX_POINTER_WORDS}. A rule goes in a part above.",
                )
            )
    return found


def _check_part(section: Section, *, closing: bool, page: Path) -> list[Finding]:
    found: list[Finding] = []
    if _words(section.title) < MIN_TITLE_WORDS:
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
    found.extend(
        Finding(
            number,
            "point",
            f"a point of {_words(text)} words holds more than one claim. One sentence, at most {MAX_POINT_WORDS} words.",
        )
        for number, text in points
        if not ROW.match(text) and _words(text) > MAX_POINT_WORDS
    )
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
    for _, target in links:
        message = _dead(target, page)
        if message:
            found.append(Finding(section.line, "dead-link", message))
    found.extend(_mechanics(section))
    return found


def check(page: Path) -> list[Finding]:
    """Every reason *page* cannot be approved as written."""
    sections, found = parse(page.read_text(encoding="utf-8"))
    tops = [section for section in sections if section.level == 1]
    if len(tops) != 1 or sections[0].level != 1:
        return [Finding(1, "title", ONE_TITLE)]
    top = tops[0]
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
    parts = [section for section in sections if section is not top]
    contract = [section for section in parts if not section.is_pointers]
    own = [section for section in top.children if not section.is_pointers]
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
        found.append(
            Finding(
                top.line,
                "size",
                f"the page holds {words} words above Pointers, over {MAX_WORDS}. Move a part to a child page and link it.",
            )
        )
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
