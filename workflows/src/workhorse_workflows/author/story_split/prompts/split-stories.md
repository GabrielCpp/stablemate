---
agent: agent
---

# Split epic `{{ workhorse_var('epic') }}` into stories

Change only the planning artifacts named by this task. Leave them uncommitted: do not install
dependencies, run repository-wide checks, stage, commit, push, or alter branches/remotes; Author commits
the work item once its turns finish.

You are the **story-split** stage. Decide the epic's stories and record them into the epic's
`## Stories` section via `ostler create story` — slugs, titles, blockers, and the seeds each
story covers. (`ostler create story` allocates the id, adds the `### <slug>` block under
`## Stories`, and scaffolds the `story.md`, whose `## Dependencies` section carries the blockers.) You do NOT write `story.md` bodies here; the per-story
stage does that next.

## Inputs (authoritative)

- Epic slug: `{{ workhorse_var('epic') }}`
- Epic directory: `{{ workhorse_var('epic_dir') }}`
- Coverage-stage rework notes to address (empty on a first split): `{{ workhorse_var('findings') }}`
{%- if workhorse_var('note') %}

## Answer to your question

{{ workhorse_var('note') }}
{%- endif %}

## Required reading

- `{{ epic_dir }}/epic.md`, especially its `## User Journeys`,
  `## Delivered Experience`, acceptance, and `## Seeds` sections. The story set must deliver the
  actor's complete journey, not merely distribute technical seeds.
- The epic's in-scope seeds, each
  already carrying research (`surface`, `legacySurface`, `backing`, `prerequisites`, and the seed's
  summary/prose). **Use that detail to size and sequence stories** — e.g. a seed whose `surface`
  is "missing" plus a separate "fidelity" seed become distinct stories; a `prerequisites` note
  drives a dependency edge. Do not size stories from the one-line summary alone. (Read seeds with
  `ostler list --type seed --epic {{ epic }} --json` if you prefer structured output.)
- This repo's **artifact grammar** — the `## Stories` grammar (the `covers` edge), the story's
  own `## Dependencies` section (the blocker edges), and slug rules:
  {{ find_by_tags("planning", "docs") | default("(none installed — mirror the best-formed existing epic's `## Stories` section)", true) }}.
- Its **planning method** — story sizing and sequencing guidance:
  {{ find_by_tags("planning") | default("(none installed — size stories so each is independently shippable)", true) }}.
  Where it says "use existing stories as templates", size stories from the **researched seed**, not
  from how any existing epic split the work — existing breakdowns are references, not templates.
- `{{ epic_dir }}/context.md` and the epic's existing `## Stories` section when present.
- The approved milestone file that lists this epic. Cross-epic readiness belongs in the milestone graph, not
  in a sibling-story blocker. A `- Blocked by:` value may name only a story in this same
  epic; use milestone `dependsOn` for cross-epic sequencing.

## Task

1. **Cover every seed.** Each seed id in the epic's `## Seeds` must be claimed by at least one story
   via that story's `--covers`. Do not drop scope.
2. **Size each story as one thing the actor can newly do.** A story is one step of the
   journey that the actor can do and see once it ships, built through the whole stack. Each
   story costs a written story, a review, a build and a QA pass, so each must be worth that
   much. Two stories are one when the actor would never ask for one without the other.
   - **The same step on a second screen or list is the same story.** Sorting the orders list
     and sorting the invoices list are one story when one mechanism serves both. Cut a second
     story only when the second surface needs work of a different kind, and name that work in
     its title.
   - **What the actor sees when a step fails belongs to the story that builds the step.** A
     refusal, an error line or an empty state is acceptance of that story, never a story.
   - **Two steps the actor can get one without the other are two stories.** The coarse
     "restore everything" story hides them, so split it.
   - **Every story must have a concrete deliverable — something it *changes or creates*.** A story
     whose work is purely *"verify already-built X still matches"* is **not** a standalone story:
     fold that verification into the acceptance criteria / QA of the story that builds X, or — if
     the surface genuinely needs new work — scope the story around that new work and let the
   parity check ride along as its QA. Watch for this when an epic layers a "fidelity" seed item
   over a surface a sibling story already implements: that's usually one story (build + verify
   parity), not a build story plus a verify story.
   - A story may be a technical enabler only when it directly unlocks a named step in this epic's
     user journey and has an externally observable boundary. Hosting, API, storage, schema, and
     infrastructure work remain stories inside the earliest journey that needs them; they never
     justify a separate epic.
   - By the final story, the actor must be able to complete the epic journey end to end in the
     running system. A set of green technical stories that leaves no usable journey is incomplete.
3. **Slice vertically — the first story is the walking skeleton.** The dependency-root story is
   the tracer bullet: the thinnest path that lets the epic's actor complete one real journey step
   end to end in the running system, carrying the unavoidable setup (scaffold, hosting, schema
   baseline) as ride-along work inside itself. Every later story **widens** a path that already
   runs — after each story the actor can do something they could not do before. A story that
   builds a layer for future stories ("the data model", "all the endpoints") with no journey step
   of its own is a horizontal slice; fold it into the earliest story whose step needs it. The full
   doctrine is in the planning skill above.
4. **Order with `--depends`.** A story depends on another only when it genuinely needs it
   first (e.g. a shared shell/navbar before pages that live in it). Keep the graph acyclic.
5. **Create each story with `ostler` — it allocates the id and scaffolds the files.** Pass a
   kebab `<slug>`; ostler records the `### <slug>` coverage block under `## Stories`, allocates the
   story id, and scaffolds `{{ epic_dir }}/stories/<slug>/story.md` with the blockers written
   into its `## Dependencies` section:
   ```bash
   ostler -C {{ code_root }} create story {{ epic }} <kebab-slug> \
     --title "<title>" \
     --covers <seed-id>,<seed-id> \
     --depends <sibling-slug>,<sibling-slug>
   ```
   Omit `--covers` for a seedless story; omit `--depends` for an independent one.
6. **Name the books a narrower story changes.** Author gives each story the union of the
   `services:` of the seeds it covers. When a story changes fewer of those books, such as one
   story per platform, set `services: [<book>, <book>]` in its `story.md` frontmatter to the books
   it changes. Author keeps a list that stays inside that union and replaces any other with the
   union.

## Output — the epic's `## Stories` section

Each `ostler create story` call adds a story block under `## Stories` in `{{ epic_dir }}/epic.md`,
carrying its `title`, allocated `id` and `covers` (the seeds), and scaffolds the story's
`story.md` — whose `## Dependencies` section states the blockers, one `- Blocked by: <slug>`
each, or the bare `(none)`. You may add optional `- phase: …` / `- effort: …` bullets to a
story block if the project tracks them. Do NOT write `story.md` body content in this stage.

After creating the stories, run `ostler doctor --epic {{ epic }}` to confirm the graph is acyclic,
every seed is covered, and no edge references another epic.

## Idempotency

If the epic already has stories, extend/refine the set (e.g. add stories to cover an uncovered
seed the coverage gate flagged) — keep stories that already have written bodies. Re-running
`ostler create story` for an existing slug is a no-op for that slug.

{%- if workhorse_var('findings') %}
## Rework notes — binding when non-empty

The rework notes above are the verdict on the split you produced last pass: either the product
manager's review findings or the deterministic validator's errors. If they are empty, this is a
first split and this section does not apply.

When they are non-empty you are **not** being asked to re-derive the split from scratch — you are
being asked to act on that verdict. It is the only reason this node is running again, and nothing
else about your inputs has changed since the last pass, so *"re-checked, seeds all covered,
`doctor` clean, no changes made"* cannot be the answer. Your own checks passing is exactly the
state that produced the notes.

Take one of two positions:

- **Act on them** — make the splits, merges, `--covers` corrections and `--depends` edges they
  name, then return `complete` describing what you changed.
- **Refuse them** — if you judge a finding wrong (the reviewer misread a seed, the split it wants
  would produce a story with no concrete deliverable, the dependency it wants is not a real
  prerequisite), return `standoff` with your reasoning. The product manager rules on it, or the
  operator does, and you are run again with the answer. Silently declining by returning
  `complete` unchanged is not an answer.
{%- endif %}

## Final response (REQUIRED, exact shape)

```json
{
  "status": "complete" | "standoff" | "blocked",
  "notes": "Stories and the seed items each covers; or why you refused the rework notes; or the blocking question."
}
```

- `complete` — the split is recorded, and any rework notes you were given are addressed.
- `standoff` — you were given rework notes and judge that no change is warranted; `notes` carries
  the rebuttal the product manager will rule on. Only valid when the rework notes are non-empty.
- `blocked` — you need a product decision before you can split at all; `notes` is the question.
{% include "pm/prompts/ledger.md" %}
