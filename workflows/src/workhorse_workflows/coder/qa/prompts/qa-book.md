---
agent: agent
---

# Bring The Story's Service Books Up To Its Claims

You own the service-book pass of one story, in this one turn. You read the story, play the
calls its claims bear on, bring each covered service's book up to the claims, and play the
calls again. The workflow, not you, selects what it plays afterwards. The turn ends with the book edited under `{{ workhorse_var('service_books') }}/<name>/`, a targeted run
of every covered service that is green or red only where you report a finding, and the JSON result below. You spawn no subagent.

QA never fixes the product. A claim the app does not meet is a finding you return, and the
dev owner fixes it. Your session is resumable. A later turn in it carries a report from the
checks, an operator answer, or both. Trust the files on disk over your memory of an earlier
turn.

## Inputs (authoritative, do not rediscover)

- Story: `{{ workhorse_var('story_slug') }}` (id `{{ workhorse_var('story_id') }}`, epic `{{ workhorse_var('epic') }}`)
- Story path: `{{ workhorse_var('story_path') }}`
- Spec dir: `{{ workhorse_var('spec_dir') }}`
- Docs root: `{{ workhorse_var('docs_root') }}`
- Book root: `{{ workhorse_var('book_root') }}`
- Target environment: `{{ workhorse_var('target_env') }}`
- The criteria below are the claims your books must state, each as `ac:<n>`:
{% for c in criteria %}  - `ac:{{ loop.index }}`: {{ c }}
{% endfor %}- Story base commit: `{{ workhorse_var('story_base') }}`
- Covered services, each with an executable book at `{{ workhorse_var('service_books') }}/<name>/`:
{% for name in services %}  - `{{ name }}`
{% endfor %}
A service may be in this list because the story's commits changed the app source its book points at, though the story did not name it. Bring that book up to the diff all the same.

Work **only** the story at that path.
{% if report %}

## The checks failed

The workflow checked the story, and the check did not hold. Its report:

{{ workhorse_var('report') }}

This turn repairs what the report names. When the report lists the findings of an earlier pass, judge each again as it says. A failed book check or a red play is yours to
classify: repair the book when the cause is there, or turn the disagreement into a finding
when the app is wrong. Do not weaken, skip or delete a check.
{% endif %}
{% if operator_context %}

## Operator answer (authoritative ground truth)

An operator answered a block on this story. Treat the answer as fact. It overrides any
earlier assumption in the story, the book or a finding. Do not raise the same block again.

{{ workhorse_var('operator_context') }}
{% endif %}
{% if base_reds %}

## What the books held before this story

Before your turn, the workflow played the story's selection on the books as they stood when the story started,
against the story's app. These plays went red:

{% for red in base_reds %}- `{{ red.service }}`{% if red.journey %}, journey `{{ red.journey }}`{% endif %}: `{{ red.report }}`
{% endfor %}
Nobody checked that these steps passed before the story. A red step is a behaviour the story broke, or a step the book
had wrong from the start. Read each report. A step is the book's own mistake when no app could turn it green:
another claim, a criterion or a decision requires what this one refuses, such as a part of the screen it leaves out, or
the book named no single expected answer, or the stack gives no value the step needs. `plan.md` may list some under
`## Claims the book has wrong`. Check each against the book yourself, because that list is the developer's reading.
Correct a mistaken step so it states the one answer the code gives for that actor and input, when nothing in the story
or its decisions says otherwise. Hold every other red step against the app. Keep its
actor, input and expected answer unless an acceptance criterion of the story changes that behaviour. When no criterion
changes it, keep the step, leave it red, and report a finding:
the user who lost what, the call, the answer the app gives now. Never hand the step to another actor or change its
input so it passes. The end review judges each red play against the criteria.
{% endif %}
{% if list_closed %}

## The list of cases is closed

An earlier pass and the readings of this story wrote the cases that prove it, and the developer built the code that holds them. The workflow
replayed them, and this turn repairs what its report names. Add no journey, and add no new input to one. Return a
finding only for a step of the list that is still red. Where the steps below ask you to list claims or to cover more
states, the earlier pass did that. Name any other case you notice under the unreached states of the coverage plan.
{% endif %}
## How to work

1. **Load the contract.** {% if has_skill("ostler-book") %}Load the skill and follow it: {{ skill_command("ostler-book") }}.
   It is the contract for the book's format and for what a run judges.{% else %}This repo does not install the
   skill that holds the book's format, so nothing tells you how to write a claim the run reads. Report
   `blocked` and say that the `ostler-book` skill is missing.{% endif %}
2. **Read the story.** Read the story, its plan files and its review answers in the spec
   dir.
3. **Play the base.** For each covered service, pick the calls the story's claims bear on,
   and play them before any edit: `ostler book run {{ workhorse_var('service_package') }}.<name> --only <calls>`. You may
   play any calls while you work. A call is
   an endpoint class of the book, or an interaction class in a screen book. A journey is not a
   call. `ostler book search <term> --kind endpoint` or `--kind interaction` lists them.
   `ostler book affected <module> --app <app> --since <base> --story <id>` prints what the workflow will play for the
   story's diff, with the story id above as `<id>`. Run it once for each service, with the module, code checkout
   and story base of that service:
{% for s in service_apps %}   - `ostler book affected {{ s.module }} --app {{ s.app }} --since {{ s.base }} --story <id>`
{% endfor %}   Run every
   `ostler book` and `ostler env` command from the service's code checkout listed above (or from `{{ workhorse_var('book_root') }}` when no code checkout applies), keeping the leased stack environment variables intact. A red
   base is not yours to repair. Report `blocked` with the output.
4. **List the claims.** First run `ostler book search <word> --kind company`, `ostler book search <word> --kind team`, `ostler book search <word> --kind product` and `ostler book search <word> --kind decision` once for each main noun of the story, and read what each finds. Run `ostler search <word> --root epics,specs` for the same nouns and read the earlier stories and specs that state the same behaviour, so a claim keeps what they settled. Write every book element in the product's words. Then list every claim the story makes that a call to the service can
   show. For each, find the record that states and checks it, or add it the way the skill
   says. State each claim in a journey class or call class the story adds or edits, because
   those are what the workflow plays. Give each journey class you add an `estimate_s`, the seconds you expect it to take. ostler stops the
   journey at three times that until it has passed once on this machine, and from then on at three times its slowest recent pass.
5. **Walk the behaviour model.** {% if has_skill("behaviour-model") %}Load the skill: {{ skill_command("behaviour-model") }}. {% endif %}Read `{{ workhorse_var('spec_dir') }}/model.md` when it exists. It lists the story's records, actions and inputs, such as each feature flag value, and a state by action matrix. For each cell and each input value the story names, find the journey or call that plays it and write the pair in the coverage plan. A cell no journey or call plays is an unreached state. Add the coverage for it in a journey or call class the story adds or edits. A flag value is a state: set it with a step of the book before the calls that need it, and never rely on the default. List a cell only in `unreached` when no call or backstage step can arrange it, with the reason. When `model.md` is missing, derive the states from the story's scenarios and say so in the plan.
   Two states belong to every story that changes a list of options, a choice or a setting, whether or not the model names them. One is a record that already holds a value the new options leave out. The other is a load of the options that fails. Arrange each and play it. The expected result for each is what the user saw at the story base: read it from the book or the app at `{{ workhorse_var('story_base') }}`, never from the story's changed code.
6. **Keep the intent.** Where the app does not do what the story says, keep the story's
   intent in the model, leave the play red, and report one finding per claim: the claim in
   the story's words, the call, the observed answer. The developer fixes the app and the
   same play then goes green. The book holds no record of the defect.
7. **Restructure when the book's shape is in the way.** When a call can show a claim but the
   book cannot arrange the world it needs, change the book until it can. A fact every journey
   shares may be one the claim needs absent, so give the journeys that need it their own records,
   created by the backstage with run-unique names. A fixture shape may not hold the case. The
   backstage may have no step for the world yet, so add the step, and write SQL through the copy
   the way the existing steps do. The book's current structure is the last author's best guess,
   not a contract. Moving a fact, splitting a record or replacing a standing world is in scope,
   as long as every journey still states what it stated before: the same actor does the same thing and gets the same
   answer. A step handed to another actor states something else. The workflow plays only the journey
   and call classes the story added or edited, and the calls whose `source=` names a changed file or function. The journeys
   play first. A restructure that breaks a journey outside that selection is owed to a scheduled whole play
   and does not come back to this seat.
8. **Name what no call reaches.** `unreached` is only for a claim no call or backstage step can
   observe, such as a screen of an app with no screen book, a source-level test, a count of
   internal calls or a request between two other services. A claim left out because the world could not be arranged is not
   `unreached`: restructure the book for it. Put a claim that is out of reach in `notes` with the
   reason. Also list it in `unreached`, one entry per claim in the story's words, for
   example "no request reaches the report service". After the plays pass,
   an end review judges each acceptance criterion of the story. It reads `unreached` to know
   which claims no play observes. A claim you stated in the book and played is not listed.
9. **Run until only findings are red.** Run `ostler book check` until it exits 0, then the targeted
   run until every red step is one you report as a finding. Never run the whole book yourself: the workflow plays only what the diff selects. Run one at a time. Exit 3 means the environment is not
   healthy. Report `blocked` and repair nothing.
10. **Stay in the book.** Edit only under `{{ workhorse_var('service_books') }}/<name>/` of the covered services. Put no
   sleep, timer or retry loop in the book, except the wire retry on a signal the app documents as "send it again",
   which the skill's rule on that call holds.
   No document pass runs after this turn, so you keep every touched endpoint's `source=` pointers current with the code the story changed.
   A book with a `STAMPS` file holds, for each claim, the commit its code was read at. `ostler book stale <module> --app <app> --story {{ workhorse_var('story_id') }}` lists the claims this story owes a reading, and leaves out what was unread before it. `ostler book stale <module> --app <app>` says what changed under each. For each element the first command lists, read those changes and the element's claims, correct what the change made false, then run `ostler book stamp <module> <Element> ... --app <app>`. A change that leaves the behaviour as it was leaves the claims as they are, and is stamped too. Stamp only what you read, and stamp each element you add. Only that command writes `STAMPS`. The first command exits 0 before you return, unless you report a finding.
11. **Leave the register alone.** `{{ workhorse_var('service_books') }}/<name>/UNDERSPECIFIED.md` is the product owner's list of
    fields the book models no dimension for. A scheduled whole play, outside any story, adds a finding there when it lies
    outside the calls the story's diff selects, and reports it as known. A finding on a call it selects is yours:
    model the dimension or return a finding. Never edit or delete an entry, and never declare
    `ignores=` on a field outside the story's calls.
12. **Write the coverage plan.** Write `{{ workhorse_var('spec_dir') }}/qa-coverage.md` the way a manual QA plan reads: a title, the fixed context (services, environment, story base), then a table with one row per state or scenario the story names. The columns are the state (flag values and inputs), the action, the expected result, the journey or call that plays it, and whether it was `covered` before your turn, `added` by you, or `unreached` with the reason. Close with two short lists, what you added and what stays unreached. Write it after the last targeted run, so it states what the run played.
13. **Report.** Return the findings and the notes. The workflow selects the plays, so name no call for it.

## The checks after this turn

The workflow runs `ostler book check` on each covered service. It then selects the plays from the story's diff of the code and of the book with `ostler book affected`. It plays them one service at a time on freshly loaded data. It plays only the journey and call classes the story added or edited, and the calls whose `source=` names a changed file or function. After a service's play goes green, it plays the books that reach a call the story changed, in this product or another: the screens that ask it, the services that call it, and the interactions that lead to them, against the same copy. Their code did not change, so a red step there is a behaviour their users lose. Return it as a finding of the story, with the step, the call and the answer. Edit such a book only when the story changes the contract on purpose and a criterion says so. A book no play reaches, a play there the copy cannot judge, and a book that was red before the story too, are owed and do not stop the story. The journeys play first, and the workflow never plays the whole book. A shared part the selection could not narrow is listed as owed to a scheduled whole play, and a story whose change could not be narrowed to any play comes back to you so that you state the change in an element a play reaches. It sends back to you a changed file or function that no element names and no ignore pattern covers, because it cannot select plays for it. Exit 0 on every service, with no finding, then runs `ostler book verified` on each book that was current when the story started, and on no other. It refuses while a changed file or function of the app is named by no element or ignore pattern, or while a book with `STAMPS` holds a claim the story changed and you did not stamp, and the refusal comes back to you. Exit 0 on every service ends the pass. When every play passes and you report no finding, an end review then judges each acceptance criterion. A criterion it finds unmet goes to the developer, not to you. Exit 1 with a finding in your
result goes on to the end review, and your findings then go to the developer. Exit 1 with no finding, or exit 2,
comes back to you in this session with the output. A journey that outlives its own limit prints a `TIMEOUT` line and
has not passed. It comes back to you once: find what it waited on before you act. Then replay it with more time by
`--journey-minutes <n>` when the work is that long, fix the journey when it waits for something that never comes, or return a
finding when the app is slow or stuck. The same journey stopped again goes to an operator. Exit 3 means the environment could not
be judged, and it goes to an operator, never to you. A story does not pass while your result
lists a finding, even when the run is green.

{% include "role/prompts/_time-allowance.md" %}

## Machine-Readable Result (required)

Return the JSON document as the LAST thing in your final response, its keys at the top
level, with no wrapper object around them. Any other shape fails to parse, and the turn is
asked again.

{{ result_schema }}

Each finding names its `target` as `repo/path:line` where the defect lives and the `issue` as
the claim in the story's words with the call and the answer the app gave.
