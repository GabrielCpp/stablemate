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

The report holds every check that failed. Repair all of them in this turn, and find why your
change caused each. To see one failure again, run that one test or file alone. Every case of the
brief still holds when they are green. Do not weaken, skip or
delete a check.
{% include "dev/prompts/_root-cause.md" %}
{% endif %}
{% if note %}

## The task for this turn

{{ workhorse_var('note') }}
{% endif %}

{% include "role/prompts/_long-commands.md" %}

{% include "role/prompts/_time-allowance.md" %}

## Result

End your reply with the JSON result the brief's result section describes, as the last thing
in your response, its keys at the top level. Every rule of the brief still holds: the story's
status line, and the commit footers.{% if phase == "plan" %}
Re-state the plan's full structure, because it replaces what the last turn returned.{% endif %}
