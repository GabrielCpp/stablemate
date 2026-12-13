---
agent: agent
---

# Write the story: `{{ workhorse_var('story_slug') }}`

Change only the planning artifacts named by this task. Leave them uncommitted: do not install
dependencies, run repository-wide checks, stage, commit, push, or alter branches/remotes; Author commits
the work item once its turns finish.

You write a story one person approves in one reading, with no code open. It holds three parts and
nothing else: **Context**, **Acceptance Criteria** and **Technical Notes**. The system design pages
and the service books hold how the product behaves. The story states the change, links the page
that holds its cases, and names where the work starts.

The coder plans, implements and runs QA against your acceptance criteria and the pages you link.
A rule copied into the story is a second copy that drifts from its page.

## Inputs (authoritative)

- Epic: `{{ workhorse_var('epic') }}`
- Story slug: `{{ workhorse_var('story_slug') }}`
- Story path: `{{ workhorse_var('story_path') }}`
{%- if workhorse_var('mockup_path') %}
- Design mockup (new screen): `{{ workhorse_var('mockup_path') }}` — a generated visual reference in the
  app's style, usually story-local as `./mockup.html`; link it from Context as the source of truth the
  criteria are judged against.
{%- endif %}

## System design pages

The milestone links these pages. Each line gives a page and the files its code takes.

{{ workhorse_var('design_pages') }}

Read every page this story changes, from its statement to its contract. A page is the authority for
the behaviour it states. The files on its line are where that behaviour is built, whether or not
they exist yet.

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

A system design page above is the authority for the behaviour it states, and the service's book is
the authority for behaviour it already models. The story restates neither. Where no page and no book
entry settles a choice the epic's seeds put in scope, make the concrete UX and interaction decision
yourself, name the choice in one sentence of Context, and state it as an observable Acceptance
Criterion. Those Acceptance Criteria become the authoritative contract for that new behavior.

Absence from the service's book is not by itself a reason to block. A new decision must not
contradict existing documented behavior, contradict a system design page, broaden the epic's scope,
or silently change another journey. Block only when the required choice would do one of those things
or the supplied sources genuinely conflict.

{% include "pm/prompts/books.md" %}

## Context (the problem and the part this story takes)

Prose with no list. Open on the whole problem as the epic states it, and link the epic. Then say
which part of that problem this story takes, and that other stories take the rest. Say who meets
that part today, what it costs them and what they get once the story ships.

Link each system design page the story changes. Name each book entry the story changes as plain
text (`<module>` `<ClassName>`, the module as `ostler book search` prints it), found with
`ostler book search` and read with `ostler book explain`, and copy none of it into the story. Link
the **visual reference** the criteria are judged against when the story has one: a running legacy
surface, or the story-local design mockup (the `mockup_path` input above, normally `./mockup.html`).

When the story has **none of those** — no page above covers the surface, the book models no entry
for it and no `mockup_path` was supplied, which is the ordinary case for a backend-only story in a
repo whose book is not built yet — there is nothing to link and its absence is not a block.
Ground the Context in the epic's seeds this story `covers`, cite any record under the repo's
decisions directory that bears on it, and say in one clause that the surface is new and undocumented.
Do not block for the want of a book entry or a mockup.

## Acceptance Criteria (what a person does and sees)

One to seven list lines. Each is one sentence of at most thirty words: one thing the journey actor
does and sees once the story ships. A technical-enabler story states instead what an operator can
verify at the running system boundary, and names the epic journey step it unlocks. A story that
needs an eighth line is two stories: return `status: "blocked"` and say so.

- State the change. A rule and its cases live on the system design page or in the book, so the line
  states what is new and links that page.
- Leave out what stays the same. An unchanged neighbour is a constraint the pages already hold.
- Never use DOM selectors, file presence, framework setup, or implementation details.
- Every loading, busy or failure state this story introduces gets its appearance and its end in the
  story: a criterion for when it appears and one for when it clears, or one line that links the page
  listing both.
- Where the story completes a journey the book models (`--kind journey`), one line says a user can
  complete it end to end.

## Technical Notes (where the work starts)

List lines only. Each line is one place in the code, in backticks, and one short clause saying what
starts there. No rule lives here. Two kinds of place count:

- A file from the lines under **System design pages** above, written exactly as that line gives it.
  The file may not exist yet.
- An existing mechanic as an exact `path::symbol`, especially the **original or prior
  implementation** of a parser, resolver, serializer or compatibility algorithm the story reshapes.

```markdown
- `crates/core/src/state/price_book.rs` holds the new value type.
- `legacy/report/formula_parser.py::FormulaParser.visit` maps supported syntax into the prior AST.
```

Name no file the design pages do not place and the repository does not hold. If no page places a
file for this story and there is no prior implementation to study, the section's whole body is
exactly `No prior implementation reference exists.` and nothing else. Any other note goes in
`## Context`.

## Write `{{ workhorse_var('story_path') }}`

`ostler create story` already scaffolded this `story.md` with `## Dependencies`, `## Fixtures`,
`## Context`, `## Acceptance Criteria`, `## Technical Notes`, and `## Implementation Status`
(`- **Status**: Not started`). Fill in the three parts and reproduce the machine-owned sections
exactly as you found them. Keep the story under 350 words above its Technical Notes. The result
reads:

```markdown
# Story: <title>

## Dependencies

- Blocked by: <sibling-slug>

## Fixtures

(none)

## Context

<the whole problem and its epic, the part this story takes, who meets it, the pages it changes>

## Acceptance Criteria

- <one thing a person does and sees>

## Technical Notes

- `<placed/or/existing/path>` <what starts there>

## Implementation Status

- **Status**: Not started
```

Add no other section. `## Fixtures` is the coder's to fill. `## Dependencies` is the story
dependency graph the planner set, and its edges change only through
`ostler update story {{ workhorse_var('story_id') }} --depends <a,b>`. The status line changes only
through `ostler set-status {{ workhorse_var('story_id') }} "<status>"`, which the coder owns.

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
