"""The `ostler system-design` commands."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ostler.system_design import check, contract, skills


def add_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    design = sub.add_parser("system-design", help="read what a system design page demands of the code")
    ops = design.add_subparsers(dest="design_op", required=True)
    asked = ops.add_parser(
        "contract", help="where a page's code goes and each skill section that binds it, as JSON")
    asked.add_argument("document", help="the design page, such as system-design/<system>/<feature>/<page>.md")
    asked.add_argument(
        "--skills", action="append", metavar="DIR",
        help="read skills from this folder in place of the repository's and the home's; repeat for more")
    held = ops.add_parser(
        "check", help="each place where a system's code tree and its pages disagree on what module holds what, as JSON")
    held.add_argument("document", help="the system page, such as system-design/<system>.md")
    held.add_argument(
        "--skills", action="append", metavar="DIR",
        help="read skills from this folder in place of the repository's and the home's; repeat for more")


def _repository(start: Path) -> Path | None:
    return next((folder for folder in (start, *start.parents) if (folder / ".git").exists()), None)


def run(args: argparse.Namespace, cwd: Path) -> int:
    document = (cwd / args.document).resolve()
    if not document.is_file():
        print(json.dumps({"document": str(document), "findings": ["no such design page"]}, indent=2))
        return 1
    repo = _repository(cwd.resolve())
    roots = [(cwd / given).resolve() for given in args.skills] if args.skills else skills.roots(repo, Path.home())
    found = check.build(document, roots, repo) if args.design_op == "check" else contract.build(document, roots, repo)
    print(json.dumps(found, indent=2))
    return 1 if found["findings"] else 0
