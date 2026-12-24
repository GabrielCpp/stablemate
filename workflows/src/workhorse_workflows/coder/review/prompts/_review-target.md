## The change under review

This turn edits nothing, commits nothing, posts nothing and installs nothing. If you run a test or command to verify a claim, run it from its package directory or with caches outside the checkout, and remove any untracked cache or scratch file it creates so every repository's working tree matches its starting state before returning. Read the change in each repository below.

{% for repo in repos %}- `{{ repo.path }}`: base `{{ repo.base }}`, head `{{ repo.head }}`{% if repo.dirty %}, with uncommitted changes{% endif %}{% if repo.commits %}. Other stories' commits sit in this range. The change under review is only these commits, oldest first: {% for sha in repo.commits %}`{{ sha }}`{% if not loop.last %}, {% endif %}{% endfor %}
{% endif %}{% if repo.generated %}
  Farrier, the tool that installs agent instructions, wrote these files of the change. They are not the story's work, so leave them unread and report nothing on them: {% for path in repo.generated %}`{{ path }}`{% if not loop.last %}, {% endif %}{% endfor %}
{% endif %}
{% endfor %}
In each repository, `git diff <base>...HEAD` shows the committed change, `git diff HEAD` shows every staged and unstaged edit, and `git status --porcelain -uall` lists the untracked files. Read each untracked file. Where a repository lists its commits, read each with `git show <sha>` in place of the range diff, and judge the code as it stands at the head. A defect that only another story's commit in the range introduced is not a candidate.
