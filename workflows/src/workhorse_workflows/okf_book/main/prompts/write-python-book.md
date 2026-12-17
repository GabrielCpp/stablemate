# python_book — write the service's book from its code

Write the three-layer book of the `{{ service }}` service, reached by: {{ kind }}. Some of the
book may already be there. Keep what is right, fix what is wrong, and add what is missing.

{% include "main/prompts/_book-inputs.md" %}
{% if format %}

The book format changed since this book was last judged against it. For each change, apply it
wherever this book uses the old form, following the current `ostler-book` skill, or say why it
does not apply to this book. Keep every behaviour the book states. The changes, oldest first:

{% for commit in format.commits %}
- `{{ commit.short }}` {{ commit.subject }}
{% endfor %}

Their diff:

```diff
{{ format.diff }}
```
{% endif %}

{% include "main/prompts/_book-gates.md" %}
