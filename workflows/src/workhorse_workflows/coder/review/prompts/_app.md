{% if services %}- Services of the change with a book:
{% for name in services %}  - `{{ name }}`
{% endfor %}{% endif %}{% if copies | length > 1 %}- Stack copies. Each runs the services named beside it, and no copy is the default. Put the `env` prefix of a copy before each command that needs its services. `<prefix> ostler env address <service>` says where a service answers.
{% for held in copies %}  - `{{ held.lease }}` runs {% for name in held.services %}`{{ name }}`{% if not loop.last %}, {% endif %}{% endfor %}. Prefix: `env{% for key, value in held.env.items() %} {{ key }}={{ value }}{% endfor %}`
{% endfor %}{% else %}{% for held in copies %}- Stack copy: `{{ held.lease }}`. Run `ostler env address <service> --copy {{ held.lease }}` from the book root to learn where a service answers.
{% endfor %}{% endif %}{% if not copies %}- No copy of the app runs for this review. Judge by reading and by tests, and say in the evidence what only the app would show.
{% endif %}