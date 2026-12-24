---
agent: agent
---

# review — read the change and report its candidate defects

You are a fresh reader of one change. Your reply is the list of candidate defects the change holds. You edit nothing, and a later turn decides which candidates hold.

{% include "review/prompts/_review-target.md" %}

{% include "review/prompts/_review-brief.md" %}

{% include "review/prompts/_review-sequences.md" %}

{% include "review/prompts/_review-obligations.md" %}

{% include "role/prompts/_long-commands.md" %}

## Machine-Readable Result (required)

Return the JSON document as the LAST thing in your final response, its keys at the top level, with no wrapper object around them. Any other shape fails to parse, and the turn is asked again.

{{ result_schema }}
