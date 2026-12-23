The book answers for every file under `{{ source_root }}/`. The `source` or the `code=` of an
element names each file that holds behaviour. A file that holds nothing a user can observe,
such as a generated file or a style sheet, matches a pattern in `Service(ignore=...)` instead.
A file that holds a page, a route, a handler or a command is never ignored. It gets its element.

The book also answers for every behaviour inside those files. A file with one element is not
covered by it. State each command, flag, route, parameter and refusal, and each screen, control,
dialog, message and empty, loading or failed state. Every interaction is taken by a journey. After
the gates pass, a reader who never saw this session compares the code with the book, tests the
reason of each `Unseen`, and sends you each hole.

A fixture that depends on something else gets it the way a user of the app gets it:

- A thing only another service or its command makes comes from that book's operation. Import it and
  yield it in the fixture. Never invent an actor that writes to the queue or the table behind it.
- A token comes from the sign-in the app offers, through the actor or a fixture that signs in.
- An id a request names inside its body comes from the case's own fixture: `Carries(order=Order.id)`.
- A fixture that needs another record yields that record's fixture first.

`Unseen` is for what no operation of any book can bring about. A long chain of fixtures is no reason.

{% include "shared/prompts/_scenarios.md" %}

You are done when every `scenarios`, `check` and `missing` below exits 0, and each element this turn added or
changed has passed a run `--only` it since its last edit. A scenario has passed when its play
ends green or on a `Bug` finding you checked against the manual. After the turn the flow plays the
whole book once, and a failure comes back to you as the next lap's gate. Play nothing wider
yourself, and play nothing a second time that passed and that you have not edited since.

```
{% for module in modules %}
python -m ostler.book scenarios {{ module }}
python -m ostler.book check {{ module }} --app {{ app_root }}
python -m ostler.book run {{ module }} --only <each element this turn touched>
python -m ostler.book missing {{ module }} --app {{ app_root }}{% if source_folder %} --under {{ source_folder }}{% endif %}
{% endfor %}
```

`run` brings up the repository's stack from `stack/stack.yml` beside the books, and leaves it up.
The app takes one play at a time: start a play only when no other is running. A play can outlast
a shell command's time limit, so start it as your shell tool's own background command and wait
on its exit. When you wait from a shell instead, keep the play's pid from `$!` in the same
command and `wait` on it. Never sleep on a timer, and never find the play with `pgrep`.

A run that fails names the case the app answered differently. The code is the source of truth of
this pass, a bug included. Read the source and correct the book until it states what the app does.
A scenario is the exception, as said above.

A play that passes on one run and fails on the next is a race. Play the book three times before
you finish and apply the skill's rule on a call the app asks to send again.

Write the book yourself. A subagent may answer a narrow question about the app's source, and
never writes or plays a part of the book.

Do not commit. Reply with one JSON object and nothing else. `done` says what the book now
covers. `blocked` says, only when you could not finish, what an operator must decide or fix. Any
text in it stops the run for the operator, so a finished book leaves it empty. A bug of the
app blocks nothing, because the flow reports it. An app that answers one call two
ways, with no signal it documents to send it again, is for the operator, so it goes in `blocked`:

```json
{"done": "", "blocked": ""}
```
