Write the Python book for the `{{ service }}` service, reached by: {{ kind }}.

The book is the package `{{ package }}/` under the book root, `{{ book_root }}`. Write only
there. The app's source is `{{ source_root }}/`. Its tests, test doubles and fixtures are no part
of the book, so read none of them.

The format is the `ostler-book` skill. Load it first, then open the reference it names for each
of those surfaces, and hold the book to its bar:
{{ skill_command("ostler-book") }}
{% if kinds | length > 1 %}

The service is reached by more than one surface, so the book is one shared model under
`{{ package }}/model/` and one service per surface, each at `{{ package }}/<surface>/service.py`
with its own surface and journeys. A record or a rule lives once, in the model.
{% endif %}
{% if "-" in service %}

The service's name holds a hyphen, so no `import` statement can spell the package. Every
module of the book imports its siblings relatively, as `from .model import ...` does, and
`python -m ostler.book` loads the package by the module name below.
{% endif %}
{% if references %}

The book root already holds finished books:
{% for reference in references -%}
- `{{ reference }}/`
{% endfor %}

Read one that is reached the way this service is, for the shape of each file.

A finished book is also the only place this book learns what another service does. Read no
source outside `{{ source_root }}/`. Where this service calls a service whose book is in that
list, this book refers to that service's records by name, as the skill's reference on
neighbours says. Where it calls a service with no book in the list, the reference names the
record by a word.
{% endif %}
{% if stack_copy %}

The app already runs on this machine, as the stack copy `{{ stack_copy }}`. Stop nothing. The
book writes each host as `ostler:` with no copy name after it, and every command that reaches
the app takes `--copy {{ stack_copy }}`. A host the book reaches that the copy does not publish
is one the book's own stack leaves out: name it in `reaches:` in `{{ package }}/ops/stack.yml`,
then `ostler env up {{ service }} --copy {{ stack_copy }}` adds it to the copy. `ostler env ls` lists the
services that copy runs.
{% endif %}

Some of the book may already be there. Keep what is right, fix what is wrong, and add what is
missing. A book that turns out shaped wrong for the app gets restructured: move the model,
split a matrix or merge two fixtures where that makes the app easier to read. The first
version of a book is never the final one.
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
{% if gate %}

The last lap ended on this:

{{ gate }}
{% endif %}

The book answers for every file under `{{ source_root }}/`. The `source` of the element that
describes a file names it: a screen, an interaction, an endpoint, a record, a router, a runtime
or a resource. A file that holds no behaviour a user reaches, such as a test, a generated file or a style sheet, is matched
instead by a pattern in the service's `App(ignore=...)`. A file that holds a page, a route or a
command is never ignored. It gets its element.

You are done when every `check` and `missing` below exits 0, run from the app root `{{ app_root }}` or from the book root with `--app`, and each endpoint, interaction, router, runtime and resource this turn
added or changed has passed a run `--only` it since its last edit. After the turn the flow plays the whole book once,
and a failure comes back to you as the next lap's gate. Play nothing wider yourself, and play
nothing a second time that passed and that you have not edited since: on a first book that
second pass is a whole play, which the flow is about to run anyway.

```
{% for module in modules %}
python -m ostler.book check {{ module }}
python -m ostler.book run {{ module }} --only <each endpoint, interaction, router, runtime or resource this turn touched>{% if stack_copy %} --copy {{ stack_copy }}{% endif %}
python -m ostler.book missing {{ module }} --app {{ app_root }}{% if source_folder %} --under {{ source_folder }}{% endif %}
{% endfor %}
```

`missing` also lists each function whose calls reach a bus send, through shared packages too. Model
each one as an Event the carrying action `emits`, with the function in that action's `source`, and
give an environment a delivery that taps it. A send no served request runs goes in
`App(ignore=...)` as `<path>::<Type.method>`. Never drop an environment's delivery to quiet it.

Write the book yourself. A subagent may answer a narrow question about the app's source, and
never writes or plays a part of the book: each one loads the skill, the book and the source again,
and each of its waits on a play rebuilds that context.

The app takes one play at a time: start a play only when no other is running. A play can outlast a shell command's time limit, so start it in the background and wait
on its exit.
The play writes a line to stderr as each journey ends. Wait on the command's exit and read those
lines to see that it moves. Never sleep on a timer.
Start it as your shell tool's own background command, which tells you when it exits. When you
wait from a shell instead, keep the play's pid from `$!` in the same command and `wait` on it.
Never find the play with `pgrep` on its command line: the pattern matches the shell that runs
the search, and the wait then sits on itself until it times out.

A run that fails names the cell the app answered differently. Decide, from the source, whether
the book or the app is wrong. A wrong book gets fixed. A wrong app gets an entry in the book's
`DISAGREEMENTS.md` and the cell keeps what the source intends. A cell whose intent no source
settles gets an entry in `UNDERSPECIFIED.md`.

A play that passes on one run and fails on the next is a race. Play the book three times before you
finish and apply the skill's rule on a call the app asks to send again.

Do not commit. Reply with one JSON object and nothing else. `done` says what the book now
covers. `blocked` says, only when you could not finish, what an operator must decide or fix. Any
text in it stops the run for the operator, so a finished book leaves it empty. A defect of the
app is found in the book's own files, which the run reports, and never in `blocked`:

```json
{"done": "", "blocked": ""}
```
