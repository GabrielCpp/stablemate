---
agent: agent
---

# Repair The Story

This turn continues story `{{ workhorse_var('story_id') }}` on this conversation. Its brief still
governs it. When you no longer hold the brief, read it again from
`{{ workhorse_var('brief_path') }}` before you act.
{% if report %}

{% include "dev/prompts/_red-now.md" %}

A red step of the book is yours too. Fix the code when it misses what the story owes, and the book when
the book states it wrong. Every case of the brief still holds when you finish, and the work is committed.
{% endif %}
{% if note %}

## The task for this turn

{{ workhorse_var('note') }}
{% endif %}

When a repair changes code or a service book, commit code changes in each code checkout first, closing each message
with one trailer block starting with `Story: {{ workhorse_var('story_id') }}` and no blank line. After the last code
commit, run `ostler book check` and `ostler book stale` with `--story {{ workhorse_var('story_id') }}` from the book root
for every covered service, read and stamp every listed element with `ostler book stamp` until both exit 0, and commit
the updated book last.

{% include "role/prompts/_long-commands.md" %}

{% include "role/prompts/_time-allowance.md" %}

## Result

Return the JSON document as the LAST thing in your final response, its keys at the top level.
Fill the plan's fields only when this repair changed the plan. The run keeps the recorded plan otherwise.

{{ result_schema }}
