# okf-book catch-up — update one book to the app's HEAD and the book format

Bring the `{{ service }}` book up to date. The book is the package `{{ package }}/`
under the book root, `{{ book_root }}`. The repository's shared actors and vendors are in
`shared/` and its stack in `stack/stack.yml`, both beside the book. Write only in those three and
under `services/third_party/` for a vendor book. The app's source is in `{{ app_root }}`. Its
tests, test doubles and fixtures are no part of the book, so read none of them.

The format is the `ostler-book` skill, in three layers: surface, business and state. Load it
first and follow its section on catch-up:
{{ skill_command("ostler-book") }}

{% if app_changed %}
The book was last verified against the commit below, and the app has changed since. Each
element listed is one whose source changed. Each file listed as unnamed is a file the book
names nowhere. Reread each, and bring the book to what the diff says:

- Update each changed element, and the business cases and proofs that rely on it.
- A side effect the diff adds or removes, such as a message published, a file written or a call
  to another service, changes what the business action does. State it on the action, through the
  shared element or the vendor book it reaches.
- Add the surface entry, business action or state that each unnamed file holds, with that file
  in its `source` or `code=`. A file whose code runs when an entry of the book is served is named
  by each element that runs it, however deep in the call chain and however pure. Only a file no
  served request runs goes in `Service(ignore=...)`: build and tool configuration, generated code
  whose source is named, command-line tools that are not the service, test support.
- Remove each claim the change made false. The code is the source of truth of this pass, a bug
  included, so the book states what the app does now.
- Write the decisions the change settles under `decisions/`. A behaviour that breaks a step of a
  manual is not settled: it is a bug the scenario reports. Write no decision that accepts it and no
  promise that asserts it. State it on the element alone.
- A pointer to a file or a symbol that no longer exists is fixed or dropped with the element it belongs to.

{% if stamped %}
`STAMPS` holds, for each claim of the book, the commit its code was read at. Under an element, the
lines below name what changed in the function its `source` names, in the code that function
calls, and in the code of another service's call whose answer the element shows. For each element listed:

1. Read those changes in the app, and the claims of the element in the book.
2. Correct each claim the change made false, and add each behaviour it brought. A change that
   leaves the behaviour as it was leaves the claims as they are.
3. Stamp the element as read: `python -m ostler.book stamp <module> <Element> ... --app {{ app_root }}`.

Stamp an element only after step 1. The stamp records that you read its code, and the next
catch-up starts from it. An element you add, or whose `source` you change, is stamped the same way.
Only that command writes `STAMPS`.
{% endif %}

{% for section in sections %}
## `{{ section.module }}`, verified at `{{ section.verified }}`

Changed elements:
{% for element in section.elements %}
- `{{ element.name }}`{% if element.files %}: {{ element.files | join(", ") }}{% endif %}

{% for change in element.changes %}
  - {{ change }}
{% endfor %}
{% else %}
- none
{% endfor %}

Files no element names:
{% for file in section.new_files %}
- `{{ file }}`
{% else %}
- none
{% endfor %}
{% if section.gone %}

Pointers to files or symbols that no longer exist:
{% for pointer in section.gone %}
- {{ pointer }}
{% endfor %}
{% endif %}

The diff of those files since `{{ section.verified }}`:

```diff
{{ section.diff }}
```
{% endfor %}
{% endif %}
{% if findings %}

The book is behind the current book format. The check of this book reports these findings.
Each one names what the current format asks. State it from what the app's code shows, and
never invent a statement to silence a finding. Keep every behaviour the book states.
{% for section in findings %}

`{{ section.module }}`, {{ section.count }} findings:
{% for line in section.lines %}
- {{ line }}
{% endfor %}
{% if section.unlisted %}
- {{ section.unlisted }} more are not listed here: run the check below to read them all.
{% endif %}
{% endfor %}
{% endif %}
{% if notes %}

The check also reports notes. A note does not fail the check, and each one is work: the current
format asks for what it names. The notes below are this batch's share of them, each kind with
its count and its elements:
{% for group in notes %}

{{ group.kind }}: {{ group.count }} notes
{% for element in group.elements %}
- {{ element }}
{% endfor %}
{% endfor %}

For each note, do one of two things. State what it asks, from what the app's code shows. Or
decline it, with one line in `declined` saying why it does not apply to that element, spelled
`<Element>: <reason>`, for example a screen the app truly never links to. When a whole kind of
note is not about the format this book is moving onto, one line `<kind>: <reason>` declines
every note of that kind. A note left with neither is unfinished work, and the run sends you
another lap with the notes that remain.

State each link the app has, even though the play then checks each landing: a landing the play
can check is the point. Play the journeys that land on what you stated, and correct what does
not land, with `python -m ostler.book run <module> --only <Element>`.
{% endif %}
{% if batch %}

This batch is {{ batch.size }} items. Do exactly these. For each one, state what it asks from the
app's code, or decline it with a reason in `declined`. Play what you stated, then reply. Do not start
on any note that is not listed here: the run hands out the next ones when this batch is committed.
The run records what you touched outside this list. The run writes each line of `declined` into the
book's `DECLINED.md`, so do not edit that file.
{% endif %}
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

Name each change in `format`, one line each, spelled `<short sha> applied: <what you changed>` or
`<short sha> not applicable: <why>`. The run plays only the calls and journeys your edits to the
book select, so a form left in the old shape fails there.
{% endif %}
{% if gate %}

The last lap ended on this:

{{ gate }}
{% endif %}

Name each element you add in `added`, spelled as its class.{% if app_changed %} The run plays the
changed elements and those you name, so a name left out goes unplayed.{% endif %} Name each
pattern you added to `Service(ignore=...)` in `ignored`, as written there.

{% include "shared/prompts/_scenarios.md" %}

You are done when, for each module below, `scenarios` and `check` exit 0{% if notes %}, every note listed above is stated or declined,{% endif %} and `stale` prints nothing under
`## Changed files no element names`.
{% if stamped %}
`## Stale elements` is empty too in {{ stamped | join(", ") }}, once each claim is read and stamped as above.
{% endif %}

```
{% for module in modules %}
python -m ostler.book scenarios {{ module }}
python -m ostler.book check {{ module }} --app {{ app_root }}
python -m ostler.book stale {{ module }} --app {{ app_root }}
{% endfor %}
```

Update the book yourself. A subagent may answer a narrow question about the app's source, and
never writes or plays a part of the book: each one loads the skill, the book and the source again,
and each of its waits on a play rebuilds that context.

{% if app_changed %}
Before you reply, play the changed elements and those you added, with their names, comma
separated, after `--only`, and repair the book until only `Bug` findings are left. `run` brings up the
repository's stack from `stack/stack.yml` and leaves it up. Run one play at a time, as your shell
tool's own background command, and wait on its exit.

```
python -m ostler.book run <module> --only <names> --out <a scratch folder>
```

A run that fails names the case the app answered differently. The code is the source of truth of
this pass, a bug included. Read the source and correct the book until it states what the app does.
A scenario is the exception, as said above. A run that exits 3 could not judge the environment.
Do not repair the book for it. Say so in `blocked`.

{% endif %}
The run stamps the book itself, so do not run `verified`. Do not commit. Reply with one JSON
object and nothing else.

{{ result_schema }}
