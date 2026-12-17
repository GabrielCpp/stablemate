# python_book — upgrade an old-form book to the three layers

Write the three-layer book of the `{{ service }}` service, reached by: {{ kind }}, in place of its
old-form book. The flow moved the old book to `{{ old_book }}/`. Write the new one from the code,
as the skill's upgrade says, and use the old book as a map only: what the service offers, where
its code sits, what a person does.

Carry over from the old book:

- every file of its `decisions/`, with `elements:` rewritten to the new class names;
- the journeys a person lives through, rewritten under `proving/`;
- the names it gave to things, where the code does not contradict them;
- every service of its `ops/stack.yml` and the templates beside it, merged into the
  repository's `stack/stack.yml` beside the books, where no other book's upgrade put them yet.

Wherever the old book and the code disagree, the code is true. Leave `{{ old_book }}/` as it is.

{% include "main/prompts/_book-inputs.md" %}

{% include "main/prompts/_book-gates.md" %}
