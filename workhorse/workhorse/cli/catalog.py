"""`workhorse-<name> catalog` — print this workflow's catalog entry as JSON."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from workhorse.catalog import entry_for

NAME = "catalog"
HELP = "Print this workflow's catalog entry as JSON"


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """No arguments — declared anyway so every command in the table has the same shape."""


def run(args: argparse.Namespace) -> None:
    print(entry_for(args.registry, Path(sys.argv[0]).name).model_dump_json())
