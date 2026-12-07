# Settle — Resolve Replay Conflict

You are running the **resolve replay** turn of the settle workflow.

Settle is moving the commits of branch `{{ branch }}` onto `{{ onto }}` in the repository `{{ repo }}` with `git rebase --onto`. The rebase stopped on conflicts in your working directory, with the rebase still open. Your job is to resolve every conflicted file so the commits of `{{ branch }}` keep their intent on top of the new base.

{% if answer %}
## Operator answer (authoritative ground truth)

The same conflict was put to the operator, and it has been answered. Treat the answer as fact. It overrides any earlier assumption. Do not raise the same block again.

{{ answer }}

{% endif %}
## Conflicted files

{% for file in files %}- `{{ file }}`
{% endfor %}

## Steps

1. Run `git status` and read each conflicted file. Understand both sides before you choose. Keep the intent of the base and of the branch's own commits. Never take one side blindly and never delete code to make a conflict disappear.
2. Edit each file until it holds no conflict marker. For a generated file, run the repository's codegen command instead of merging by hand.
3. Stage each resolved file with `git add <file>`.
4. Do **not** run `git rebase --continue`, `git rebase --abort`, `git commit` or `git push`. Settle continues the rebase and pushes.

If resolving a file needs a product choice that neither side makes, leave that file as it is, stage nothing for it and report `blocked`. State the choice as a question in `notes`, naming the file.

{% include "shared/prompts/_time-allowance.md" %}

## Output

Return the JSON document as the LAST thing in your final response — its keys at the top level, with no wrapper object around them. Any other shape fails to parse and the node is retried.

{{ result_schema }}
