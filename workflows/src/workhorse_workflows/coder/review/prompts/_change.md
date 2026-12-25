{% for repo in repos %}- `{{ repo.path }}`: {% if repo.dirty %}`git diff {{ repo.base }}`, then each new file `git status --short -uall` lists{% else %}`git diff {{ repo.base }}..{{ repo.head }}`{% endif %}{% if repo.commits %}, only the commits {% for sha in repo.commits %}`{{ sha }}` {% endfor %}{% endif %}
{% if repo.generated %}  Leave these generated files unread, and report nothing about them:
{% for path in repo.generated %}  - `{{ path }}`
{% endfor %}{% endif %}{% endfor %}
Read the diff and the code that calls it, one step out. Look for:

- a wrong result, a lost write, a race or a security hole;
- a condition that is true in a state where the event it stands for did not happen;
- something that worked before the change and no longer does: a flag that is off, an old path, a held value an option list no longer offers;
- a broken rule of the books, of a decision or of the repository's own instructions;
- a second copy of code the repository already has, and a test that cannot fail.
