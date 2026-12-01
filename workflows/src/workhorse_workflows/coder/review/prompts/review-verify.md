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
- A candidate that says an input can occur is dropped for "it does not occur" only when the product's code or a stated contract excludes the input. A test fixture, a mock or a generated source shows what a test holds, not what the product receives, so it never settles that the input is absent. Where nothing but a fixture speaks against the input, the candidate stays and `evidence` names the input.
- A candidate whose claim turns on what a library, a browser or a service does at runtime, beyond what this repository's code and config state, is not dropped by reasoning from that code and config. The repository states what it asks of the runtime, never what the runtime returns. Drop it only on an observation made in this turn, such as a test or a command that ran and showed the value. Without one, the candidate stays and `evidence` says which observation would settle it.
- `evidence` quotes or cites what you read.
- Two candidates that name the same defect become one verdict, with the other's number in `merged`.
- Rewrite each confirmed `target` to `repo/path:line`.

## Machine-Readable Result (required)

Return the JSON document as the LAST thing in your final response, its keys at the top level, with no wrapper object around them. Any other shape fails to parse, and the turn is asked again.

{{ result_schema }}
