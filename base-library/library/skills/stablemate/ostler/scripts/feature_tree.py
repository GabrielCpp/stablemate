#!/usr/bin/env python3
"""Keep a feature tree linked, covering its books, and whole through a rewrite."""

from __future__ import annotations

import argparse
import ast
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

PARTS = ("Why", "What", "Who", "How")
CHILDREN = ("Areas", "Features")
QUESTIONS = "Questions only the owner can answer"
NOT_KNOWN = "Not known"
GENERATED = (*CHILDREN, QUESTIONS)
SURFACE = {"Screen", "Endpoint"}
LINK = re.compile(r"\]\(([^)#\s]+)[^)]*\)")
LABELED = re.compile(r"\[([^\]]+)\]\(([^)#\s]+)\)")
QUOTED = re.compile(r'"([^"\n]+)"')
PART_OF = re.compile(r"^Part of \[.*\]\(.*\)\.$")
SOURCED = re.compile(r"\]\(|\bInferred\b|\bNot known\b|\b[Ss]tated in\b")
MARKS = ("Inferred", "Not known", "Stated in")
DASHES = re.compile("[–—]")


@dataclass
class Page:
    path: Path
    header: str
    statement: str
    sections: list[tuple[str, str]]

    @classmethod
    def read(cls, path: Path) -> Page:
        header, _, body = path.read_text().partition("\n\n")
        pieces = re.split(r"^## (.+)$", body, flags=re.M)
        lead = [line for line in pieces[0].strip().splitlines() if line.strip() and not PART_OF.match(line)]
        sections = [(name.strip(), text.strip()) for name, text in zip(pieces[1::2], pieces[2::2], strict=True)]
        return cls(path, header, " ".join(lead), sections)

    def part(self, name: str) -> str:
        return next((text for title, text in self.sections if title == name), "")

    def pins(self) -> set[str]:
        line = re.search(r"^pins: (.+)$", self.header, re.M)
        return {pin.strip() for pin in line[1].split(",")} if line else set()


class Tree:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.pages = {path.resolve(): Page.read(path) for path in sorted(self.root.rglob("*.md"))}

    def parent(self, path: Path) -> Path | None:
        if path == self.root / "index.md":
            return None
        index = path.parent / "index.md"
        return index.parent.parent / "index.md" if path == index else index

    def children(self, path: Path) -> list[Path]:
        if path.name != "index.md":
            return []
        listed = [(path.parent / target).resolve() for _, target in LABELED.findall(self.pages[path].part(self.listing(path)))]
        found = [child for child in self.pages if child != path and self.parent(child) == path]
        return sorted(found, key=lambda child: (listed.index(child), "") if child in listed else (len(listed), str(child)))

    def walk(self, path: Path) -> list[Path]:
        return [path] + [page for child in self.children(path) for page in self.walk(child)]

    def listing(self, path: Path) -> str:
        return CHILDREN[0] if path == self.root / "index.md" else CHILDREN[1]

    def title(self, path: Path) -> str:
        parent = self.parent(path)
        if parent is None:
            return self.root.parent.name.replace("-", " ").title()
        for text, target in LABELED.findall(self.pages[parent].part(self.listing(parent))):
            if (parent.parent / target).resolve() == path:
                return text
        name = path.parent.name if path.name == "index.md" else path.stem
        return name.replace("-", " ").capitalize()

    def summary(self, path: Path) -> str:
        statement = self.pages[path].statement
        if statement.startswith(self.title(self.root / "index.md")) or statement[1:2].isupper():
            return statement
        return statement[:1].lower() + statement[1:]

    def render(self, path: Path) -> str:
        page = self.pages[path]
        kept = [(name, text) for name, text in page.sections if name not in GENERATED]
        generated: list[tuple[str, str]] = []
        children = self.children(path)
        if children:
            lines = [f"- [{self.title(child)}]({os.path.relpath(child, path.parent)}): {self.summary(child)}" for child in children]
            generated.append((self.listing(path), "\n".join(lines)))
        parent = self.parent(path)
        if parent is None:
            asked = [
                f"- [{self.title(other)}]({os.path.relpath(other, path.parent)}): {' '.join(self.pages[other].part(NOT_KNOWN).split())}"
                for other in self.walk(path)
                if self.pages[other].part(NOT_KNOWN)
            ]
            if asked:
                generated.append((QUESTIONS, "\n".join(asked)))
        at = next((index + 1 for index, (name, _) in enumerate(kept) if name == PARTS[-1]), len(kept))
        sections = kept[:at] + generated + kept[at:]
        lead = [page.statement]
        if parent is not None:
            lead.append(f"Part of [{self.title(parent)}]({os.path.relpath(parent, path.parent)}).")
        blocks = [page.header, *lead] + [f"## {name}\n\n{text}" for name, text in sections]
        return "\n\n".join(blocks) + "\n"


def surface(books: list[Path]) -> set[str]:
    found = set()
    for book in books:
        parts = book.resolve().parts
        module = ".".join(parts[parts.index("services") :])
        for source in sorted(book.rglob("*.py")):
            for node in ast.parse(source.read_text()).body:
                bases = {base.id for base in getattr(node, "bases", []) if isinstance(base, ast.Name)}
                if isinstance(node, ast.ClassDef) and bases & SURFACE:
                    found.add(f"{module}:{node.name}")
    return found


def index(tree: Tree) -> int:
    changed = 0
    for path in tree.pages:
        text = tree.render(path)
        if text != path.read_text():
            path.write_text(text)
            changed += 1
    print(f"{changed} of {len(tree.pages)} pages rewritten")
    return 0


def check(tree: Tree, books: list[Path]) -> int:
    problems: list[str] = []
    links: dict[Path, set[Path]] = {}
    for path, page in tree.pages.items():
        name = path.relative_to(tree.root)
        if not page.statement:
            problems.append(f"{name}: no statement under the header")
        problems += [f"{name}: {part} is missing or empty" for part in PARTS if not page.part(part)]
        if page.part("Why") and not SOURCED.search(page.part("Why")):
            problems.append(f"{name}: Why links no source and says neither Stated in, Inferred nor Not known")
        text = path.read_text()
        links[path] = {(path.parent / target).resolve() for target in LINK.findall(text) if "://" not in target}
        problems += [f"{name}: link leads nowhere: {target}" for target in sorted(links[path]) if not target.exists()]
        if tree.render(path) != text:
            problems.append(f"{name}: its generated links are out of date, run index")
    reached: set[Path] = set()
    waiting = [tree.root / "index.md"]
    while waiting:
        path = waiting.pop()
        if path in tree.pages and path not in reached:
            reached.add(path)
            waiting += links[path]
    problems += [f"{path.relative_to(tree.root)}: no link leads here from index.md" for path in sorted(tree.pages.keys() - reached)]
    wanted = surface(books)
    pinned = set().union(*(page.pins() for page in tree.pages.values()))
    problems += [f"{element}: no page pins it" for element in sorted(wanted - pinned)]
    print("\n".join(problems) or f"{len(tree.pages)} pages cover {len(wanted)} screens and endpoints")
    return 1 if problems or not wanted else 0


def held(text: str) -> dict[str, list[str]]:
    return {
        "links": sorted(LINK.findall(text)),
        "labels": sorted(set(QUOTED.findall(text))),
        "parts": re.findall(r"^## (.+)$", text, re.M),
        "pins": re.findall(r"^pins: .*$", text, re.M),
        "marks": [mark for mark in MARKS for _ in range(text.count(mark))],
    }


def same(tree: Tree) -> int:
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=tree.root, capture_output=True, text=True, check=True).stdout.strip()
    problems = []
    for path in tree.pages:
        name = path.relative_to(top).as_posix()
        before = subprocess.run(["git", "show", f"HEAD:{name}"], cwd=top, capture_output=True, text=True, check=False)
        if before.returncode:
            continue
        text = path.read_text()
        old, new = held(before.stdout), held(text)
        problems += [f"{name}: {kind} changed, lost {sorted(set(old[kind]) - set(new[kind])) or 'a count'}" for kind in old if old[kind] != new[kind]]
        if DASHES.search(text):
            problems.append(f"{name}: holds an em or en dash")
    print("\n".join(problems) or f"{len(tree.pages)} pages hold what they held at the last commit")
    return 1 if problems else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("index", help="write each page's parent link, child list and the root's questions").add_argument("root", type=Path)
    checking = commands.add_parser("check", help="fail on a missing part, a dead link, stale generated links, or a screen or endpoint no page pins")
    checking.add_argument("root", type=Path)
    checking.add_argument("--book", type=Path, action="append", required=True, help="a book folder whose screens and endpoints need a page")
    commands.add_parser("same", help="fail when a rewrite lost a link, a label, a part, a pin or a source mark").add_argument("root", type=Path)
    args = parser.parse_args()
    tree = Tree(args.root)
    if args.command == "index":
        return index(tree)
    if args.command == "check":
        return check(tree, args.book)
    return same(tree)


if __name__ == "__main__":
    sys.exit(main())
