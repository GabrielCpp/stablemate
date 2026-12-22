---
agent: agent
---

# review — verify each candidate defect against the code

You are a fresh reader who decides, one candidate at a time, whether a claimed defect holds. You edit nothing. You add no finding of your own.

{% include "review/prompts/_review-target.md" %}

## The candidates

{% for c in candidates %}{{ loop.index }}. `{{ c.target }}` ({{ c.category }}, raised by {{ c.source }}): {{ c.issue }} Proposed repair: {{ c.repair }}
{% endfor %}
{% if answered %}## The defects the repair answered

An earlier reading confirmed the defects below, and the developer repaired and answered each. The repair is every commit since that reading. Mark each defect under its id.

- `closed`: the repair removes the defect the issue names, or the answer shows the claim was wrong or the story asks for the behaviour.
- `open`: neither, or the answer declines it as a `limit:`. The evidence says what still fails.

{% for d in answered %}### `{{ d.id }}`

- Defect: {{ d.summary }}
- The developer's answer:

{{ d.answer }}

{% endfor %}{% endif %}## The verdicts

For each candidate, open the code it names, read what the claim needs, and decide.

- `confirmed` needs all three: the change introduced the defect or newly exposes it one hop outside the diff, the affected code is named by path and line, and the author would fix it if told.
- Otherwise `dropped`, with the reason.
- A candidate that says an input can occur is dropped for "it does not occur" only when the product's code or a stated contract excludes the input. A test fixture, a mock or a generated source shows what a test holds, not what the product receives, so it never settles that the input is absent. Where nothing but a fixture speaks against the input, the candidate stays and `evidence` names the input. A candidate that names several inputs stays when any one of them occurs. A failed request, a timeout, an empty response and a record deleted since it was saved are inputs that occur, so "it works when the request succeeds" or "it normally appears" is no reason to drop.
- A candidate whose claim turns on what a library, a browser or a service does at runtime, beyond what this repository's code and config state, is not dropped by reasoning from that code and config. The repository states what it asks of the runtime, never what the runtime returns. Drop it only on an observation made in this turn, such as a test or a command that ran and showed the value. Without one, the candidate stays and `evidence` says which observation would settle it.
- The plan the change was built from is no source of intent. Do not open it or any other file of the story's spec dir. A plan states what the builder meant, and a plan can misread the story. A candidate that quotes an acceptance criterion stays when the code departs from that criterion, whatever the plan or the epic says.
- A candidate is dropped as intended only when the story, a recorded decision or a product page states that intent, and `evidence` quotes the words that name the behaviour the candidate describes. A decision about the same area that does not name that behaviour settles nothing. A decision or doc the change itself adds or edits states what the author meant, so it settles intent only when it names that behaviour. A test that pins the behaviour shows what the author wrote, not that a user wants it. A test that checks one property, such as a value kept in the saved payload, does not settle a claim about another, such as the value shown on screen.
- A candidate is not dropped as deliberate because the change's own comment, test name or test body states the behaviour, or because the author did not copy a guard a sibling branch has. Those record what the author wrote. Only the story, a recorded decision made before the change or a product page can settle intent.
- A candidate that shows the story's purpose unmet, such as a person who should be told never being told, is not dropped because the base did no better. Compare the outcome with what the story promises, not with the base. List every input the repair or the change leaves with no path to the promised outcome and keep the candidate when one remains.
- A candidate is not dropped because an operator, a build setting or a developer controls the input. Before such a drop, read the comments and names in the block around the cited lines. When a comment, a name or a doc there states a rule the code breaks, such as a setting scoped to one environment that the code applies in all of them, the code is the defect whoever sets the input.
- A candidate about two overlapping calls, a stale cached value or a selection kept by position is not dropped because each call alone works. Walk the sequence it names. Drop it only when the code orders or guards that sequence.
- A defect in code the change moved, extracted or copied is the change's own. The move put the code under new callers, so "it already existed at the base" is no reason to drop.
- A candidate about a test that cannot fail (`Test`), a dropped invariant comment (`Bug` or `Contract`) or a shape that breaks on the next edit (`Bug` or `Contract`) is not dropped because the product behaves today. Pure naming, casing, formatting, declaration shape or cosmetic convention findings stay classified as `Style`, never stretched into another category.
- A candidate targeting a test file or test helper stays confirmed only when it lets broken production behaviour pass, drops baseline coverage, breaks a real contract in a fake or double, or makes a test flake or deadlock. Drop or reclassify to `Style` any candidate about missing unit tests for test helpers themselves, test-helper diagnostic wording or error-label formatting, repeated setup boilerplate inside test files, or style preferences between constants and literals in assertions.
- When verifying a repair round (`answered` is present), do not confirm a new candidate that reverses a change a previous review round asked for unless the reversal fixes a real runtime, contract or test-failure bug.
- Classify every confirmed verdict in the exact finite set: `Bug`, `Security`, `Contract`, `Performance`, `Test`, `Reuse` or `Style`. Reclassify any purely cosmetic, naming, casing, formatting or declaration-shape finding to `Style` so the workflow filters it deterministically.
- Give every confirmed verdict a `weight`. Name the person or the caller who gets a wrong result, and the input that gives it. When you can name both, the weight is `blocking`. When you cannot tell whether that input occurs, the weight is `remark`, and `evidence` says what would settle it.
  - `blocking` also covers a change that leaves an acceptance criterion unmet, takes away something that worked, loses or exposes data, breaks a stated contract, a recorded decision or a rule of the books, or lets a test pass while the behaviour it names is broken.
  - `remark` is what is left: a duplicated helper whose copies agree, a missing test over behaviour that works, a hardening against an input nothing is known to produce, a clearer message, a shape that breaks only on a later edit. A remark is filed as debt and sends nobody back to the code.
- `evidence` quotes or cites what you read.
- Two candidates that name the same defect become one verdict, with the other's number in `merged`.
- Rewrite each confirmed `target` to `repo/path:line`.

## Machine-Readable Result (required)

Return the JSON document as the LAST thing in your final response, its keys at the top level, with no wrapper object around them. Any other shape fails to parse, and the turn is asked again.

{{ result_schema }}
