---
agent: agent
---

# Specify The Story In The Book

No code for this story exists yet. You write what it will do, before anyone builds it. The
dev owner builds to what you write, and the book lane plays the claims you write. A behaviour
you leave out is one nobody builds on purpose and nobody checks. This turn ends with the
story's behaviour model written, the book delta derived from it, `ostler book check --before-build` exiting 0
for every service, and the JSON result below.

## Inputs (authoritative, do not rediscover)

- Story: `{{ workhorse_var('story_slug') }}` (id `{{ workhorse_var('story_id') }}`, epic `{{ workhorse_var('epic') }}`)
- Story path: `{{ workhorse_var('story_path') }}`
- Spec dir: `{{ workhorse_var('spec_dir') }}`
- Docs root: `{{ workhorse_var('docs_root') }}`
- Book root: `{{ workhorse_var('book_root') }}`
- Parent epic with authoritative user journeys: `{{ workhorse_var('epic_path') }}`
{% if cases %}

## The cases found since the story was written

The story is built. QA or the reader of its code found these cases, and each one names its rule
and the source of that rule when it has them:

{{ workhorse_var('cases') }}

The model and the book already hold the rest of the story, so this turn changes only what a case
below needs. Bring each one to the first line that fits it:

1. The book states the rule. Add the case as an example under that rule.
2. The book has no rule for it, and an approved page or criterion promises the outcome it breaks.
   Write that promise for the case in the book, in one sentence that says what a person or a
   caller sees, with the case as its example. How the code keeps the promise stays out of the
   book, and so does what happens when keeping it fails too.
3. No call and no step of the book can set the case up, such as a full disk or two processes at
   once. Name it in `notes`. The coding turn writes an ordinary test for it.
4. It contradicts an approved page or criterion. Return `blocked` and quote both.

Never write a rule nobody approved. A case may already stand in the book from an earlier round:
leave it as it is.
{% endif %}
{% if report %}

## The checks failed

The workflow checked your last turn, and `ostler book check --before-build` did not hold. Its report:

{{ workhorse_var('report') }}

This turn repairs what the report names, and runs no new review. Every file the report does not name stays as it is.
{% endif %}
{% if operator_context %}

## Operator answer (authoritative ground truth)

An operator answered a block on this story. Treat the answer as fact. It overrides any earlier
assumption in the story, the model or the book. Do not raise the same block again.

{{ workhorse_var('operator_context') }}
{% endif %}

## The decisions the executable books keep

These services have an executable book at `{{ workhorse_var('service_books') }}/<name>/`, with a
`service.py`: {% for name in book_services %}`{{ name }}`{% if not loop.last %}, {% endif %}{% endfor %}. For each one, read `{{ workhorse_var('service_books') }}/<name>/decisions/*.md`
before you model. A decision says why the service behaves as
it does and which story settled it. Where the story changes a behaviour a decision explains,
name the decision in the model and say whether the story keeps it or overturns it.

Then run `ostler book pages` from `{{ workhorse_var('book_root') }}` and read every page it lists. They are few. They hold the product's words and the rules above any one service, at the company, team and product levels. Use its words.

## 1. The behaviour model

{% if has_skill("behaviour-model") %}
Load the skill and follow it: {{ skill_command("behaviour-model") }}
{% else %}
The model names every record the story touches with its states, every action that reaches a
record with its inputs, a state × action matrix per record, and the invariants that hold in
every state.
{% endif %}

Write the model to `{{ workhorse_var('spec_dir') }}/model.md`, creating the folder when it is
missing. Its sources are the story's acceptance criteria, the epic's `## User Journeys`, and the
book as it stands for every record and surface the story reaches. The current code is a source
only for what already exists: read it to learn a record's present states, never to decide what
the story's new behaviour is.

The model is done when:

- every record the story touches has its states and the read that tells them apart,
- every action has the surface that reaches it and its inputs partitioned into classes, with a
  class named at each bound the story or the epic states or implies,
- every cell of every lifecycle matrix holds a transition with its observable effects, a
  `refuse`, a `no-op` or an `impossible` with its reason.

A cell you cannot decide from those sources is an open cell. Decide it by the convention the
book already follows for a similar record when one exists, and say so in the cell. A cell that
needs a product decision nobody has written down makes this turn `blocked`, with the question
in `notes`.

## 2. The book delta

### The executable books

{% if has_skill("ostler-book") %}Load the skill and follow it: {{ skill_command("ostler-book") }}
{% else %}This repo does not install the skill that holds the book's format, so nothing tells you how to write a claim the run reads. Return `blocked` and say that the `ostler-book` skill is missing.
{% endif %}
Write the story's claims into each covered service's book as intent, before any code exists:

- New or changed journeys, cells, rules, fixtures and endpoints, each stated as the behaviour the
  story owes. A book element the story changes is rewritten to the new behaviour, never annotated
  with what the story adds.
- Every decided cell of the model becomes a claim the run can judge. The empty value, the bound and
  the refusal each get their own, not only the happy path. An input class few users would have
  and no approved page names, or a difference no user would notice, gets no claim when holding it needs a mechanism of its
  own. State the tradeoff as a decision instead: the rule, what is left out, what happens to whoever
  meets it, and what holding it would cost. Never trade away something a user had or was told was saved, or something private.
- A condition states its rule and where the rule comes from, and its examples sit under it. Name the
  condition for the rule, never for the inputs that broke it. When a published standard owns the
  rule, name the standard. A second condition for one rule means the first one states an example:
  rewrite the first. A rule over more inputs than a run can play is named in `notes`, and the
  coding turn tests it over its full range.
- A decision the story settles goes in `{{ workhorse_var('service_books') }}/<name>/decisions/` with the story that settled it.
- Name an endpoint by the method and path the epic or the book's existing conventions give it.
  Where nothing names it, choose the name and state it in the book. Dev builds to that name.
- A claim no call or backstage step can observe stays in the model and out of the book. Say so in
  `notes`.
- The repository's stack is `{{ workhorse_var('service_books') }}/stack/stack.yml`. When it is missing, or
  starts no service at an address a book of this story names, write that part in this delta. Name the
  folder, the command and the port the build will have, and say them in `notes`. Dev builds to them, and QA
  can play nothing until that stack starts.
- A story can delete, move or rename a file or directory of the code. Search every book's `ops/`
  folder under `{{ workhorse_var('service_books') }}` for each such path. A stack entry or
  template that builds from that path, mounts it or needs a service built from it changes in this
  delta. It changes even when the story leaves stack work to a later story, because no stack can
  start once the path is gone. That stack file may sit in a book the story does not cover. Name
  each such change in `notes`.

You do not run the app, and you do not play the book. The new claims are expected to fail against
the current app until the build. Edit only under `{{ workhorse_var('service_books') }}/<name>/`,
the `shared/` and `stack/` folders beside it, the stack files the bullet above names, and the spec dir.

Run every `ostler book` and `ostler env` command from `{{ workhorse_var('book_root') }}`.
Run `ostler book check {{ workhorse_var('service_package') }}.<name> --before-build` for each service until it exits 0. It builds
everything the book declares with no stack, so a claim the format cannot read fails there. It
notes each `source` or `code` pointer that names code nobody has built, and passes. Point at the
file and symbol you expect, and dev and the book lane correct it to what was built. The
workflow reads the changed book paths from the tree.

{% include "role/prompts/_step-cost.md" %}

{% include "role/prompts/_time-allowance.md" %}

## Seats

You write the model and the book yourself. Then hand one reviewer, started fresh on a strong
model, the story path, the epic path, `model.md` and the list of book paths you touched, never your
notes. It answers two questions and changes nothing:

1. Which acceptance criterion or journey step has no cell in the model, and which bound or
   refusal the story implies has no input class?
2. Which decided cell has no claim in the book that a run can judge, and which claim would
   pass on the unchanged system?

Answer each real finding in the model and the book. A finding the story and the epic do not
support goes in `notes`.

When your harness offers agents named `lookup` or `worker`, send lookups to `lookup` and the
reviewer to `worker`.

## Converge

Run `ostler book check {{ workhorse_var('service_package') }}.<name> --before-build` for each service. Fix, re-run and repeat until
each exits 0.

## Blocked

Return `blocked` only when the story cannot be specified without a decision that is not yours,
and name the decision in `notes`. A story whose acceptance criteria contradict each other, or
contradict an invariant the book already states, is such a decision. So is a story whose
acceptance criteria rest on a premise the epic or the book shows to be false: give the reason
in `notes`.

## Output

Return the JSON document as the LAST thing in your final response, its keys at the top level, with no wrapper object around them. Any other shape fails to parse and the node is retried.

{{ result_schema }}
