---
agent: agent
---

# Write the story: `{{ workhorse_var('story_slug') }}`

Change only the planning artifacts named by this task. Leave them uncommitted: do not install
dependencies, run repository-wide checks, stage, commit, push, or alter branches/remotes; Author
validates and delivers after all authoring turns finish.

You write a **focused story**: enough for the coder to know the goal, what behavior to build, which
invariants QA must preserve, and where prior implementation mechanics can be studied. Four sections
of substance — **Context**, **Acceptance Criteria**, **Non-Functional Acceptance Criteria**, and
**Technical Notes** — and nothing else.

The coder workflow owns the depth. It plans, implements across **as many iterations as the goal
needs**, files **follow-ups** for work the goal turns out to require, and runs real QA against your
acceptance criteria. An over-specified story does not make the coder more correct — long, detailed
stories have still shipped with whole defects unnoticed — it just rots and misleads.

> Do NOT enumerate a proposed component plan, gap table, parity matrix, libraries, or required
> skills. Technical Notes point to existing mechanics; they do not prescribe the coder's design.

## Inputs (authoritative)

- Epic: `{{ workhorse_var('epic') }}`
- Story slug: `{{ workhorse_var('story_slug') }}`
- Story path: `{{ workhorse_var('story_path') }}`
{%- if workhorse_var('mockup_path') %}
- Design mockup (new screen): `{{ workhorse_var('mockup_path') }}` — a generated visual reference in the
  app's style, usually story-local as `./mockup.html`; link it from Context as the source of truth the
  criteria are judged against.
{%- endif %}

{%- if workhorse_var('note') %}

## Answer to your question

{{ workhorse_var('note') }}
{%- endif %}

## Required reading

- The parent `epic.md` — read its `## Stories` section to find THIS story's entry (its `covers`
  edge) and its `## Seeds` section for the seeds that story covers, so the Context reflects the
  right scope.
- The book of each service the story's `services:` frontmatter names: the entries this story changes.
- This repo's **artifact grammar** — the story file layout:
  {{ find_by_tags("planning", "docs") | default("(none installed — mirror the best-formed existing story)", true) }}.

## Authority for new behavior

This workflow authors the product contract; it does not merely transcribe behavior already in the
service's book. When the epic's seeds and story entry put a goal in scope, you may make the concrete UX
and interaction decisions needed to make that goal buildable and independently verifiable. State
each decision explicitly as observable Acceptance Criteria. Those Acceptance Criteria become the
authoritative contract for the new behavior.

Absence from the service's book is not by itself a reason to block. The book stays
authoritative for behavior it already models, so a new decision must not contradict existing
documented behavior, broaden the epic's scope, or silently change another journey. Block only when
the required choice would do one of those things or the supplied sources genuinely conflict.

{% include "pm/prompts/books.md" %}

## Ground the story in the book

Search the book of each service the story names with `ostler book search`, and `ostler book explain`
each entry the story changes. Name those entries in `## Context` as plain text (`<module>`
`<ClassName>`, the module as search prints it) and do not copy them into the story. If the book models no entry for this surface,
link the design mockup instead and say in one clause that the surface is new. If no mockup was
designed either, a backend-only story where the mockup gate deliberately produced none, ground the
Context in the epic's seeds this story `covers` and say in that same clause that the surface is new
and undocumented. Do not block for the want of a book entry or a mockup.

## Context (what & why — short)

A few sentences in the user's terms: what surface or behaviour this story is about, where it lives,
and what "done" means at a high level (e.g. "at parity with the legacy X editor"). Name the surface
by naming **the book entries you read** (above) so the scope is grounded rather than asserted. Link the
**visual reference** the criteria are judged against, when this story has one: a running legacy
surface (rewrite projects), or — when there is no live reference — the **story-local design mockup**
for this surface (the `mockup_path` input above, normally `./mockup.html`). A spec, legacy route, or
captured evidence all qualify. When the story has **none of those** — no `mockup_path` was supplied
and the book models no entry for this surface, which is the ordinary case for a backend-only story in
a repo whose book is not built yet — then there is no visual reference to link and
its absence is not a block. Ground the Context in the epic's seeds this story `covers`, cite any
record under the repo's decisions directory that bears on it, and say in one clause that the
surface is new and undocumented. This orients the coder; it is **not** a spec and not a build plan.

## Acceptance Criteria (what the coder builds)

A concise checklist of the **new or changed observable outcomes** the coder must deliver, phrased as what
the journey actor sees or does. A technical-enabler story may instead use what an operator can
verify at the running system boundary, but must name the epic journey step it unlocks. Never use DOM
selectors, file presence, framework setup, or implementation details:

- Behaviour and correctness (e.g. "typing in one field changes only that field; checking one box
  checks only that box").
- Visible content (e.g. "section titles and field labels show the translated names, not internal
  codes").
- Changed states the goal introduces: happy path plus empty / loading / error / reachability only
  where this story builds or changes them.
- Every loading, busy or failure state this story introduces gets a criterion for when it appears
  and one for when it clears. For example: "when the request fails, the spinner stops and the submit
  button works again", and "the failure message goes away when the person submits again".

The criteria MUST cover the parts of the book this story changes, read with `ostler book explain`, never invented:

- **The documented user journey(s)** — the book's journeys (`--kind journey`) the surface takes part in: at least
  one AC that a user can complete the typical end-to-end use case (e.g. "a signed-in user can open
  the editor, change a value, save, and see it persisted on reload").
- **Context-conditional chrome** — a screen element the book shows only in some contexts: an AC
  for its presence *and* absence in each context the story touches (e.g. "the project picker is
  shown on the projects list but hidden inside an open project").
- **Transient feedback** — an action whose outcome the book models as a flash/toast/
  confirmation: an AC that the feedback **appears then clears** (e.g. "saving shows a confirmation
  that then disappears"), not merely that a control exists.

One check per item, each independently verifiable from user-visible behavior once built. Do not put
"ensure existing X remains unchanged" here: that is not behavior to build and belongs under
Non-Functional Acceptance Criteria. These
criteria are the contract the coder's QA verifies against the cited source of truth, so make them
about real behavior — not the mere presence of an element in the DOM.

## Non-Functional Acceptance Criteria (invariants, quality and code health)

List inherited invariants, runtime constraints and code-health obligations placed in play by this
story: compatibility, security, accessibility, performance bounds, data integrity, idempotency,
unchanged neighboring journeys, and local refactoring or deduplication in modules this story
reshapes so touched surfaces leave behind one clean owner rather than parallel copies or orphaned
wiring. This section **does not add implementation scope** for unrequested user features beyond the
covered seeds, while **QA must still prove** each runtime invariant and code review checks each
structural obligation after the functional change. Keep the list selective and concrete. Do not
restate every behavior of the parent surface.

State each item so an observer or reviewer can verify it at a user, operator, API, persistence,
runtime or module boundary. Prefer a concrete bar such as "shared user lookup and attribute writes
go through one tenant-scoped helper with no duplicate handler copies" or "the active bundle still
contains no executable source" over vague adjectives like "clean code" or "remains secure". Fold
cohesive refactoring of touched modules here instead of splitting tiny cleanup stories. If the story
puts no invariant or structural obligation in play, write exactly `(none)`.

## Technical Notes (existing mechanics, not a build plan)

Inspect the repository's existing and read-only legacy/reference implementation for mechanics that
materially reduce rediscovery. Cite each useful location as an exact backticked `path::symbol` and add
one short clause explaining the mechanism, especially the **original or prior implementation** of a
parser, injector, resolver, serializer, or compatibility algorithm. For example:

```markdown
- `legacy/report/formula_parser.py::FormulaParser.visit` maps supported syntax into the prior AST.
- `legacy/report/formula_injector.py::inject_formulas` resolves owner-scoped dependencies.
```

Point to evidence; do not prescribe new files, types, libraries, or architecture. If there is truly no
prior implementation to study, the section's whole body is exactly
`No prior implementation reference exists.` and nothing else. Any other note goes in `## Context`.

## Write `{{ workhorse_var('story_path') }}`

`ostler create story` already scaffolded this `story.md` with `## Dependencies`, `## Fixtures`,
`## Context`, `## Acceptance Criteria`, `## Non-Functional Acceptance Criteria`, `## Technical
Notes`, and `## Implementation Status` (`- **Status**: Not started`). Fill in the four prose
sections and preserve the machine-owned sections. The result should read:

```markdown
# Story: <title>

## Dependencies

- Blocked by: <sibling-slug>      # reproduce verbatim; `(none)` when nothing blocks it

## Fixtures

(none)                            # reproduce verbatim; the coder's plan lane fills this in

## Context

<a few sentences: the goal, where it lives, what done means, link to source of truth>

## Acceptance Criteria

- <observable, user-facing outcome>
- <…>

## Non-Functional Acceptance Criteria

- <invariant QA must preserve, not behavior to build>

## Technical Notes

- `<existing/path>::<symbol>` <concise prior mechanic>

## Implementation Status

- **Status**: Not started
```

Do not add Description, Evidence, Verification setup, QA, or Required skills sections — the coder
discovers all of that. Leave `## Implementation Status` as scaffolded; do not hand-edit the
`- **Status**:` line — status transitions go through `ostler set-status {{ workhorse_var('story_id') }} "<status>"`
(the coder owns them).

`## Fixtures` is not yours to write either. It names the QA arrangements this story's plan
stands up — `- Fixture: <name>` per declared fixture — and which those are is not knowable
until the plan exists. Leave it exactly as scaffolded; the coder fills it.

`## Dependencies` is likewise not yours to write. It is the story dependency graph — one
`- Blocked by: <sibling-slug>` per blocker, or the bare `(none)` — and the planner already set it.
**Reproduce it exactly as you found it**: never invent, reorder, reword or drop a line, and never
replace it with prose. Dropping a blocker does not simplify the story; it lets the coder start work
whose prerequisite does not exist yet. Edges change only through
`ostler update story {{ workhorse_var('story_id') }} --depends <a,b>`.

## No open questions

Resolve the call or leave it out — do not ship `TBD` / `TODO` / `open question` / "decide whether".
Make in-scope interaction choices yourself under the authority rule above. If a decision changes
scope, contradicts an existing source, or genuinely needs the operator, return
`status: "blocked"` with the precise question in `notes` instead of writing indecision into the story.

## Final response (REQUIRED, exact shape)

```json
{
  "status": "written" | "blocked",
  "notes": "one line: the goal this story sets, or the blocking question."
}
```
{% include "pm/prompts/ledger.md" %}
