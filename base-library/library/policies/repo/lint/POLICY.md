---
name: lint
description: "The rule for a repository whose Makefile has a `lint` target: a commit lands only when `make lint` passes. An agent commit check runs the target, and a workflow's commit meets the same check."
commit_checks:
  - run: scripts/check_lint.py
    budget: 120
---

## A commit passes `make lint`

Every agent commit runs `make lint` from the repository root, and a failure refuses the
commit with the target's output. Fix the finding, restage, and commit again.

The target reads the working tree, so an unstaged edit can refuse the commit too.
