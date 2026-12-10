---
agent: agent
---

# Continue The Phase

This turn continues the {{ workhorse_var('phase') }} phase of story
`{{ workhorse_var('story_id') }}` on this conversation. Its brief still governs it, and this
note carries only what changed since your last turn. When you no longer hold the brief, read
it again from `{{ workhorse_var('brief_path') }}` before you act.
{% if report %}

## The workflow sent this turn back

{{ workhorse_var('report') }}

Fix what this report names, and leave the rest of the work as it stands. Do not weaken, skip
or delete a check.
{% endif %}
{% if findings %}

## Defects handed to you

These defects are open, and each one needs a section in the answer file:

{{ workhorse_var('findings') }}
{% endif %}
{% if note %}

## The task for this turn

{{ workhorse_var('note') }}
{% endif %}

{% include "shared/prompts/_time-allowance.md" %}

## Result

End your reply with the JSON result the brief's result section describes, as the last thing
in your response, its keys at the top level. Every rule of the brief still holds: the story's
status line, the commit footers, and every gate green before you claim `ready`.{% if phase == "plan" %}
Re-state the plan's full structure, because it replaces what the last turn returned.{% endif %}
