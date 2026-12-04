## The change under review

This turn edits nothing, commits nothing, posts nothing and installs nothing. Read the change in each repository below.

{% for repo in repos %}- `{{ repo.path }}`: base `{{ repo.base }}`, head `{{ repo.head }}`{% if repo.dirty %}, with uncommitted changes{% endif %}
{% endfor %}
In each repository, `git diff <base>...HEAD` shows the committed change, `git diff HEAD` shows every staged and unstaged edit, and `git status --porcelain -uall` lists the untracked files. Read each untracked file.
{% if repairs %}
## What this change repairs

An earlier reading of this story confirmed the findings below, and this change holds the developer's repair of them. A repair applies the reviewer's proposal, and that reviewer did not see every test and caller of the code. So read each repair against the base: list every path that reached the changed code there and worked, under each state of each flag it reads, the off state included, through each legacy or fallback branch, for each kind of caller and with the data a person already holds. A path that worked at the base and fails, is refused or loses data at the head, when the story does not ask for that, is a candidate.

{% for f in repairs %}### `{{ f.id }}`

- Target: `{{ f.target }}`
- Issue: {{ f.issue }}
- Proposed repair: {{ f.repair }}
{% if f.answer %}- The developer's answer:

{{ f.answer }}
{% endif %}
{% endfor %}{% endif %}