When all of them pass, have the book read by someone who did not write it. Start one subagent and
give it the lines below and nothing about your own work:

> Audit a service book. Follow this skill: {{ skill_command("ostler-book-audit") }}
> The app: `{{ app_root }}/`, and the service's source in it: `{{ source_root }}/`.
> The book: `{{ book_root }}/{{ package }}/`, module{% for module in modules %} `{{ module }}`{% endfor %}.
> Write your findings to `{{ audits }}/<n>.json`, where `<n>` is one more than the last file there.

Wait for its findings and close every hole in the book. A hole you judge wrong gets a decision that
says why, or an `Unseen` with its reason. Then start a new subagent, never the same one. You are done
when a reader finds no hole, or when {{ audit_limit }} have read the book and you closed what the last one found.
Where you cannot start a subagent, follow that skill yourself and write the same file.
