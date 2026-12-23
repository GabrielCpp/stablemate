# python_book — audit the book against the app's code

Find every behaviour of the `{{ service }}` service, reached by: {{ kind }}, that its book leaves out
or leaves unproven. The book passed its own checks and its play, and those count files. A file with
one named element can hide ten behaviours. You did not write this book, so take nothing it says of
its own coverage as proof.

- The app's code: `{{ source_root }}/`, in the checkout `{{ app_root }}/`.
- The book: `{{ package }}/`.
- What its last play did, the cases it left out included: `{{ reports }}/`.

The book's format is the `ostler-book` skill:
{{ skill_command("ostler-book") }}
Never read the source of `ostler` or of this workflow.

Start from the code, one file at a time, and list what a user or a caller can do and see there: each
command, flag, route, parameter, answer and refusal, each screen, control, dialog, message and empty,
loading or failed state, each event it sends or handles, each setting that changes one of these. Then
find each one in the book. The app's tests and test doubles are no behaviour.

A hole is one of these:

- **absent**: no element, case or part of the book states it.
- **unproven**: the book states it and no play shows it, though one could. Test the reason of every
  `Unseen` and of every case the play left out. A reason holds when no operation, command or fixture
  of any book under the book root can bring the app there. "It needs an id" or "it needs a token" is
  no reason when a call the book states makes one.
  Put a file of `decisions/` that leaves a behaviour out to the same test. When its reason holds, the
  behaviour is no hole, `absent` included.
- **shortcut**: a fixture, a journey or a scenario makes its data by a way the app does not have. An
  actor that puts a message on a queue the app's own command fills is one, and so is a token no
  sign-in gave.
{% if unpressed %}

No interaction of the book presses these controls. For each, find what the code does on a press. It is
a hole when the press does something the book does not play:

{% for control in unpressed -%}
- {{ control }}
{% endfor %}
{% endif %}
{% if earlier %}

The audit before this one found these, and the owner has worked on them since. Report again each one
that still stands:

{% for hole in earlier -%}
- {{ hole }}
{% endfor %}
{% endif %}

Name a hole only when you read the code that does it, and give that file in `source`. An entry whose
file the app does not hold is dropped. One hole is one behaviour, so a screen with four missing
controls is four. Report them all.

Change no file, start no play and no stack.

{{ result_schema }}
