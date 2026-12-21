"""``groom where``: the runs that worked on something, and the repositories and branches the work landed on."""

from __future__ import annotations

import argparse
import datetime
import json
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from groom.run_labels import Match

SHOWN = 40
STANDINGS = ("ran here", "also moved", "own branch")


def where(value: str, key: str = "", workflow: str = "", as_json: bool = False) -> None:
    """Print every run that answers to ``value``, exact matches first, newest first in each."""
    from groom import run_labels, store

    found = run_labels.search(value, key=key, workflow=workflow)
    if as_json:
        print(json.dumps([_entry(one) for one in found], indent=2))
        return
    if not found:
        limits = "".join(f", {name} {limit}" for name, limit in (("key", key), ("workflow", workflow)) if limit)
        print(f"no runs match {value!r}{limits} in {store.db_path()}.")
        return
    for one in found[:SHOWN]:
        print(f"{one.workflow or '-'} {one.run_id}  {_day(one.first_seen)} to {_day(one.last_seen)}")
        print(f"  {one.key} {one.value}" + ("" if one.exact else "  (partial match)"))
        for place in one.places:
            aside = "" if place.standing == run_labels.OWN else f"  ({STANDINGS[place.standing]})"
            print(f"  {place.text}{aside}")
    runs = len({(one.run_id, one.run_dir) for one in found})
    cut = f", the first {SHOWN} of {len(found)} matches shown, --json prints all" if len(found) > SHOWN else ""
    print(f"\n{runs} run(s){cut}.")


def _entry(one: Match) -> dict[str, Any]:
    return {
        "run": one.run_id,
        "workflow": one.workflow,
        "run_dir": one.run_dir,
        "key": one.key,
        "value": one.value,
        "exact": one.exact,
        "places": [
            {"repository": place.repository, "branch": place.branch, "standing": STANDINGS[place.standing]}
            for place in one.places
        ],
        "first_seen": one.first_seen,
        "last_seen": one.last_seen,
    }


def _day(stamp: float) -> str:
    return datetime.datetime.fromtimestamp(stamp).strftime("%Y-%m-%d %H:%M")


def register_subparser(subparsers: argparse._SubParsersAction[Any]) -> None:
    """Attach `groom where` to the root CLI parser."""
    parser = subparsers.add_parser(
        "where",
        help="Find runs by what they worked on: a story, epic or service id, a run id, a repository or a branch.",
    )
    parser.add_argument("value", help="The whole id, or part of one.")
    parser.add_argument("--key", default="", help="Match only this label, as its workflow names it: story, epic, service.")
    parser.add_argument("--workflow", default="", help="Limit to one workflow name.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Machine-readable output.")
