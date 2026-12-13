#!/usr/bin/env python3
"""Refuse a commit while the repository's ``make lint`` fails.

It runs the target from the repository root over the working tree, whatever paths the
commit names. The target's output goes to stderr when it fails.
"""

from __future__ import annotations

import subprocess
import sys


def main() -> int:
    try:
        ran = subprocess.run(["make", "lint"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    except FileNotFoundError:
        print("make is not installed, so `make lint` cannot run.", file=sys.stderr)
        return 1
    if ran.returncode == 0:
        return 0
    print(ran.stdout.decode("utf-8", errors="replace").strip(), file=sys.stderr)
    print("`make lint` fails. Fix the finding, restage, and commit again.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
