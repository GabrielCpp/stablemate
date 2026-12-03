#!/usr/bin/env python3
"""Fail when a running copy of the stack would recreate containers on its next bring-up."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys

RECREATE = re.compile(r"Container (\S+)\s+Recreate\s*$")


def recreated(output: str) -> list[str]:
    """The containers a compose dry run says it would recreate, each once."""
    names: list[str] = []
    for line in output.splitlines():
        found = RECREATE.search(line)
        if found and found.group(1) not in names:
            names.append(found.group(1))
    return names


def verdict(names: list[str], allowed: int) -> tuple[int, str]:
    if len(names) <= allowed:
        return 0, f"{len(names)} containers would be recreated, at most {allowed} allowed"
    return 1, f"{len(names)} containers would be recreated, at most {allowed} allowed: {', '.join(names[:5])}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--copy", required=True, help="the run's copy, as `ostler env compose --copy` takes it")
    parser.add_argument("--allow", type=int, default=0, help="containers that may be recreated")
    args = parser.parse_args(argv)
    done = subprocess.run(
        ["ostler", "env", "compose", "--copy", args.copy, "--", "up", "--detach", "--no-build", "--dry-run"],
        capture_output=True, text=True, check=False)
    if done.returncode != 0:
        print(done.stderr.strip() or "compose dry run failed", file=sys.stderr)
        return 2
    code, message = verdict(recreated(done.stdout + done.stderr), args.allow)
    print(message)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
