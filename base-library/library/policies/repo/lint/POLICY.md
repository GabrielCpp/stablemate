---
name: lint
description: "The rule for a repository whose Makefile has a `lint` target: finished work passes `make lint`. `farrier checks all` runs the target with the repository's other checks."
commit_checks:
  - run: scripts/check_lint.py
---

## Finished work passes `make lint`

`farrier checks all` runs `make lint` from the repository root with the repository's other
checks. Do not run the target yourself. Fix what the checks report and commit the fix.

The target reads the working tree, so an unstaged edit can fail it too.
