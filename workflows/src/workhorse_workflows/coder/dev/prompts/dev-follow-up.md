---
agent: agent
---

# Repair The Story

{% if fresh_session %}
This is a fresh focused repair turn for story `{{ workhorse_var('story_id') }}`. Repair every
item under `## What is red now`. Read the story brief from `{{ workhorse_var('brief_path') }}`
if you need story context.
{% else %}
This turn continues story `{{ workhorse_var('story_id') }}` on this conversation. Its brief still
governs it. When you no longer hold the brief, read it again from
`{{ workhorse_var('brief_path') }}` before you act.
{% endif %}
{% if report %}

{% include "dev/prompts/_red-now.md" %}

A red step of the book is yours too. Fix the code when it misses what the story owes, and the book when
the book states it wrong. Every case of the brief still holds when you finish, and the work is committed.

Before you finish:
- Re-run every failing gate command listed under `## What is red now` and verify it exits 0.
- If this repair edited product code in a booked service, run `ostler book check`, `ostler book stale`,
  and `ostler book stamp` as the final step before committing.
{% endif %}
{% if note %}

## The task for this turn

{{ workhorse_var('note') }}
{% endif %}

{% include "role/prompts/_long-commands.md" %}

{% include "role/prompts/_time-allowance.md" %}

## Result

Return the JSON document as the LAST thing in your final response, its keys at the top level.
Fill the plan's fields only when this repair changed the plan. The run keeps the recorded plan otherwise.

{{ result_schema }}
