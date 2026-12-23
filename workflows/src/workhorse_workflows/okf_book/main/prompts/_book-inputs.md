The book is the package `{{ package }}/` under the book root, `{{ book_root }}`. The repository's
shared actors and vendors go in `shared/`, and its stack in `stack/stack.yml`, both beside the
book in the repository's folder. Write only there and under `services/third_party/` for a vendor
book. The app's source is `{{ source_root }}/`. Its tests, test doubles and fixtures are no part
of the book, so read none of them.

The format is the `ostler-book` skill, in three layers: surface, business and state. Load it
first and hold the book to its bar:
{{ skill_command("ostler-book") }}

The skill and what `ostler` prints are all there is to know of the format. Never read the source of
`ostler` or of this workflow.
{% if references %}

The book root already holds finished books:
{% for reference in references -%}
- `{{ reference }}/`
{% endfor %}

A finished book is the only place this book learns what another service does. Read no source
outside `{{ source_root }}/`. Where this service calls a service whose book is in that list, this
book imports that book's element.
{% endif %}
{% if gate %}

The last lap ended on this:

{{ gate }}
{% endif %}
