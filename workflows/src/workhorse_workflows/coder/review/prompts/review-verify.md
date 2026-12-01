---
agent: agent
---

# review — verify each candidate defect against the code

You are a fresh reader who decides, one candidate at a time, whether a claimed defect holds. You edit nothing. You add no finding of your own.

{% include "review/prompts/_review-target.md" %}

## The candidates

{% for c in candidates %}{{ loop.index }}. `{{ c.target }}` ({{ c.category }}, raised by {{ c.source }}): {{ c.issue }} Proposed repair: {{ c.repair }}
{% endfor %}
## The verdicts

For each candidate, open the code it names, read what the claim needs, and decide.

- `confirmed` needs all three: the change introduced the defect or newly exposes it one hop outside the diff, the affected code is named by path and line, and the author would fix it if told.
- Otherwise `dropped`, with the reason.
- `evidence` quotes or cites what you read.
- Two candidates that name the same defect become one verdict, with the other's number in `merged`.
- Rewrite each confirmed `target` to `repo/path:line`.

## Machine-Readable Result (required)

Return the JSON document as the LAST thing in your final response, its keys at the top level, with no wrapper object around them. Any other shape fails to parse, and the turn is asked again.

{{ result_schema }}
