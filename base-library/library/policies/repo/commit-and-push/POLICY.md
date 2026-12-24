---
name: commit-and-push
description: "The standing procedure every finished change lands under: one concern per commit, staged by explicit path never `-A`, a Conventional Commits subject release-please can read, and a push over HTTPS with `gh` holding the credential rather than the human's SSH key, then one run of `farrier checks all` when the work is finished. The scope vocabulary and the story-id footer are templated per repo; a repo with a follow-on step adds it through `commit_epilogue`."
hooks:
  - stage: commit-msg
    run: scripts/check_commit_message.py
---

# Commit

Load {{ skill_link("commit") }} before you stage or commit anything. It holds the
procedure: one concern per commit, staging by explicit path, and a subject
release-please can read. The `commit-msg` hook rejects a subject that breaks it, and
`--no-verify` only gets an unreleasable commit in.

## The checks run once, when the work is finished

`farrier checks all --since <the commit you started from>` runs every check this
repository declares over all you committed, lint included, and reports every failure
together. Who runs it depends on the session:

- **With a person in the conversation:** they run it. Do not run it, and do not run lint.
- **Inside a workflow:** the workflow runs it after your turn. Do not run it.
- **Alone, with neither:** run it once, after your last commit. Repair everything it
  reports, commit the repair, and run it again.
