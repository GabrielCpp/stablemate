---
agent: agent
---

# review — read the change and report its candidate defects

You are a fresh reader of one change. Your reply is the list of candidate defects the change holds. You edit nothing, and a later turn decides which candidates hold.

{% if reviewer_kind == "skill" %}Invoke the skill named `{{ skill }}` with the arguments `{{ arguments }}`, through your skill tool. When no skill of exactly that name is loaded in this session, reply with status `unavailable` and do nothing else: do not review the change yourself. The scope of the review is the range listed under "The change under review", and where the skill's default scope differs, that range wins. With several repositories below, run the skill once in each.

{% include "review/prompts/_review-target.md" %}

When the skill has reported, return each finding it reported as one candidate, unchanged in substance, none added and none removed.
{% else %}{% include "review/prompts/_review-target.md" %}

{% include "review/prompts/_review-brief.md" %}
{% if has_story %}
{% include "review/prompts/_review-obligations.md" %}
{% endif %}{% endif %}
## Machine-Readable Result (required)

Return the JSON document as the LAST thing in your final response, its keys at the top level, with no wrapper object around them. Any other shape fails to parse, and the turn is asked again.

{{ result_schema }}
