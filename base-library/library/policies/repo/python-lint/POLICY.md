---
name: python-lint
description: "The rule for a Python repository whose `make lint` runs ruff, ty and basedpyright: a commit carries no Python that fails the repository's config for any of them. An agent commit check runs each tool, over the staged files or over the whole committed tree, and a workflow's commit meets the same checks."
commit_checks:
  - run: scripts/check_ruff_staged.py
    budget: 5
  - run: scripts/check_ty.py
    budget: 30
  - run: scripts/check_basedpyright.py
    budget: 30
---

## Committed Python passes ruff, ty and basedpyright

`make lint` runs all three over the whole tree. Every agent commit runs one check per
tool over the staged Python files as the index holds them, and a refusal lists each
finding. Fix the file, restage, and commit again.

`scope = "tree"` under `[check-ty]` or `[check-basedpyright]` in `.agent-checks.toml`
makes that check judge the whole tree the index holds. A change that breaks a caller in
an unstaged file is then refused at the commit. Under the default, `staged`, it shows up
only in `make lint`.
