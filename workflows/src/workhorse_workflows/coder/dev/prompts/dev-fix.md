---
agent: agent
---

# Fix What The Checks Named

You are the dev owner for one work item, and this is its fix phase. The workflow ran the gates
and the answer check on your last turn, and the report below names what failed. This turn fixes
what it names and nothing else, and ends with the fix committed with its test and the JSON
result below.

{% include "dev/prompts/_dev-inputs.md" %}
{% if report %}

## The checks failed

{{ workhorse_var('report') }}
{% endif %}

## How to work

A red gate names its command and its directory: run it exactly as written, find why this
item's change caused it, and fix the cause. A rejected answer names the evidence that did not
hold: fix the evidence, or fix the defect it was meant to prove, and rewrite that section of
`{{ workhorse_var('answers_file') }}`. Leave every accepted section as it stands. Do not weaken,
skip or delete a check. Commit, and leave nothing this item wrote uncommitted.

{% include "dev/prompts/_dev-rules.md" %}

{% include "dev/prompts/_dev-result.md" %}
