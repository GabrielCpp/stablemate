---
name: milestone-writing
description: "Write, review, or live-author milestones, epics, and stories. Load when creating, splitting, grilling, or authoring a milestone or story."
tags: [planning, docs]
applyTo: "**/products/*/milestones/*/**/*.md"
---

# Author milestones

A milestone is the contract for one release outcome:

```text
one milestone -> ordered epics -> vertical stories
```

It tells Author what the release makes true and which decisions every epic preserves.
Author cuts the epics and the stories. The milestone never does.

[[contract-writing]] is the only writing style of the folder: load it before you write a page,
and take the voice, the shape and the limits of every page from it. This skill says which pages
exist, what each one holds and which headings the tools read.

## The boundary

Write one milestone when all of its scope has one release gate. Phases, layers, migrations
and rollout steps stay inside it. Two parts that can ship and be accepted apart are two
milestones. The reverse test catches one that is too small:

> If this shipped by itself, could a person recognize a finished outcome?

Areas never replace this test. An area is a part of one release, approved with the others.

## The folder

`ostler create milestone <slug> "<title>"` makes the folder, picks its number and mints its
id. `ostler path milestone <slug>` prints it. The number carries the order of the milestones.

```text
milestones/NNNN-<slug>/
  milestone.md                        the release, approved alone
  areas/<area>/
    area.md                           what the release changes in that area
    journeys/<journey-slug>.md        one journey per file
    mockups/<journey-slug>.html       one mockup per journey that changes a screen
    grills/<topic>.md                 one settled grill per file
    artifacts/<subject>.md            one subject per file: a measurement, a format, an inventory
  grills/<topic>.md                   only what spans several areas
  artifacts/<subject>.md              only what spans several areas
```

**An area is a part of the product, named as its users name it:** the project editor, the
report, the orders, the accounts, the billing. Take the areas from the product's system
design when it has some. A layer, a service, a phase or an epic is not an area. Each area
holds at least one journey of its own, and each journey sits in the area where the person
ends it. A milestone has at most seven areas. One area is enough for a small release.

**One file holds one thing.** A journey, a mockup, a grill topic or an artifact never shares
a file with another. A reader opens the one they need, and a change to one shows as one file
in the history.

**The journey slug joins the files.** It is the journey's title lowercased, with each run of
other characters replaced by `-`. The mockup carries the same stem as the journey.

A milestone with no `areas/` folder is the older shape, one page for the whole release, and
every tool still reads it. Cut it by area when you next change its scope.

## The pages

Headings below are fixed, because ostler and Author read them. You choose the heading of the
closing part.

### `milestone.md`

```markdown
---
type: milestone
title: <what the release changes, for whom>
status: proposed
---

# <the same title>

## Epics
## Outcome
## Release Boundary
## Areas
## Non-Goals
## <closing>
```

The optional keys are `id`, `kind`, `dependsOn`, `sourceItems` and `epics`. `kind: technical` marks
the milestone described in `A technical milestone` below. A page without it is a feature milestone.

- **Epics** belongs to ostler. `ostler milestone epics <milestone> <epic>...` writes it and the
  `epics:` key, in coding order. Leave both empty while the milestone is `proposed`.
- **Outcome** opens on who is in what situation today and what it costs them. Then each point is
  one thing the release makes true, numbered: `- R1. <what becomes true for whom>`. Author
  splits the release by these points and refuses a milestone with none. An eighth outcome is a
  case of another one, or a second milestone.
- **Release Boundary** says this is one release and names its gate. It separates what must
  switch over together from what may land before. When the first story has a fixed shape, name
  the one journey it proves.
- **Areas** holds one point per area. The point states the main thing the area changes, then
  links its page, so the owner can approve the release from this page alone. When one area
  hands something to another, one paragraph walks that path in order.
- **Non-Goals** names the near outcomes the release leaves out, one point each. A limit the
  person still meets and a finding that serves no outcome land here too. The owner reads
  both before approval.

The outcomes hold what the owner asked for, and they bound the milestone. An area, a journey or
a decision that serves none is a non-goal until the owner asks for it. The owner widens the
release.

A rule that binds every area is a point of the release boundary. A rule of one area stays there.

### `areas/<area>/area.md`

```markdown
# <who gets what in this area>

## User Journeys
## Architecture Decisions
## Constraints
## Acceptance
## <closing>
```

- **User Journeys** holds one point per journey: what the person ends with, linked to its page.
- **Architecture Decisions** holds each decision already made as `- D4 (R1, R2). <the choice,
  and the reason that rules out the tempting other one>`. The number is unique across the whole
  milestone, and the parentheses name the outcomes it serves. Author refuses a decision
  that names none.
- **Constraints** holds each rule a plausible build of this area would break.
- **Acceptance** holds what a reviewer can see in the running product, one line per outcome.
  It covers every journey and every decision of the area.

Architecture Decisions and Constraints leave the page when the area has none. An area that
outgrows a part is two areas, or it holds detail that belongs on a design page. A rewrite or a
migration names the source of truth it is judged against in the area that carries it, and each
source must be readable by the Author run.

### `areas/<area>/journeys/<journey-slug>.md`

```markdown
---
services: [web-app, api-service]
---

# <what the person sets out to do>
```

`services` lists the books under `services/` the journey goes through, and doctor refuses a
book that does not exist. The opening says who the person is, what they set out to do and
what they have at the end. One part walks the steps and links the manual, the design page and
the mockup. A second part holds what the person meets when something goes wrong, only for what
this release changes. A journey that outgrows its page is two journeys.

### Mockups, grills and artifacts

- A **mockup** draws the screens of one journey, at the path above. A screen two journeys
  share is drawn in the journey that changes it most, and the other links it.
- A **grill** keeps the question, the answer chosen and the reason, so a later reader sees why
  a decision holds. What it decided is a decision of the area. `grills/design.md` holds the
  assumptions of the design: what was taken as true, what was built on it, the evidence, and
  what to redo when it is wrong.
- An **artifact** is evidence: a measurement, an inventory, a source format. It opens by saying
  what it answers and for whom. One that a later design replaced is deleted, never kept beside
  it, because the history holds it.
  Its parts say what the evidence shows. The evidence itself, such as rows, code or a file
  layout, sits under `Pointers`, one line or one block per item.

`Open Decisions` is a heading doctor refuses on every page. Settle the question first.

## A technical milestone

A technical milestone removes one cause of debt and changes nothing a person sees. These
milestones are the technical roadmap. They sit on the same shelf and run beside the features,
so debt never waits for the feature roadmap to end.

`ostler create milestone <slug> "<title>" --technical` makes the page, with four headings:
`Outcome`, `Release Boundary`, `Acceptance` and `Non-Goals`. It has no areas, journeys or mockups.

- **Start from a cause, never from a record.** `workhorse-review-debt run` groups the debt
  register by cause and lists the causes in the order to fix them. One cause is one milestone.
  `sourceItems` names every record the cause explains.
- **Outcome** says what the cause costs the people who build on that code, then what is
  gone or simpler after it, as `- R1.` points.
- **Acceptance** holds two things: every existing case of the parts it touches still passes
  unchanged, and the thing the outcome names is gone, by a check a reader can repeat.
- **A cause that needs a new rule, or changes what a person meets, is a feature.** Propose it
  as a feature milestone and leave it out of this one.
- **Keep it short enough to land in days.** A long one drifts away from the features that land
  meanwhile.
- **Close what nobody would notice.** A record whose cause costs nobody anything is dropped with
  its reason. A cause in code no milestone will change can wait.

The owner approves the ordered list, then each milestone as any other. When the milestone is
delivered, close its records with `ostler backlog prune`.

## What lives elsewhere

| What | Where |
|---|---|
| Labels, screen states, counts, timings, exact wording | the manual, the mockup, the design page |
| How a part works, its files and its stores | the system design book, which `ostler path systems` prints |
| The design of a format or an artifact the product makes | the product's `features/<feature>/`, as [[decompose]] says |
| A rule that still binds after the release | a product page, filed as [[ostler]] says |
| Epics, stories, an order of work | Author |
| Plans, reviews and evidence of one story | the story's `spec/` folder |

A page links what it rests on with a relative path. The epic and story splits read every
design page the folder links, from the milestone, an area or a journey. Each use case step
and design section on those pages gets a story that delivers it, or is reported as a gap by
`ostler system-design gaps <milestone>`. Link a page only when this release builds from it.

## The status

| Status | Meaning |
| --- | --- |
| `proposed` | Being written or reviewed. Author does not read it. |
| `approved` | The owner approved it. Author may start. |
| `authored` | Author wrote valid epics and stories from it. |
| `delivered` | The release is available. |
| `superseded` | Another milestone replaced it. |

Several milestones of a product can be `approved` at once, and a run builds the one it names.
`dependsOn` holds a milestone back until the ones it names are built. Two milestones that rewrite
the same thing may still run together: the second to finish is moved on top of the first and
every case is played again. Order them with `dependsOn` only when one needs what the other makes.

A writer sets `proposed`, and `approved`
only on the owner's explicit word. The workflow sets `authored`, and the release sets
`delivered`.

## Session order

1. Write the outcomes, then name the areas.
2. Write `milestone.md` and one `area.md` per area, from research on today's product.
3. Grill it. File each settled topic in its area and fold the decision into the area page.
4. Run [[decompose]] where a design is needed, and link the pages it wrote. Its first slice
   goes to the release boundary. What it lets go or rejects goes to the non-goals. Its
   assumptions go to `grills/design.md`.
5. Write one page per journey, then the mockup of each journey that changes a screen.
6. Run [[self-grill]] on the milestone. Its screen trace cuts each control no rule asks for
   and ties each value on a mockup to a stored field.
7. Run the checks of the ready gate.
8. Present `milestone.md` to the owner. Silence is not approval.

## Ready gate

- `ostler doctor` reports no finding on the milestone. It reads `milestone.md`, each
  `area.md` and each journey page: the fixed headings have prose, every area and every journey
  is linked from the page above it, every link resolves, and every journey names its books.
- The page check of [[contract-writing]] exits 0 on every Markdown page of the folder, and
  `milestone.md` passes its cold reader.
- The owner set `status: approved`.

Doctor warns while the milestone is `proposed` and errors from `approved` on. Author runs the
same check and refuses to start on an error.

## A milestone authored before its design

Stories written before the design pages name parts the design may not hold. Take the
milestone back to `proposed` and run the session order from step 4. Then sort its stories:

- **Passed QA.** The story stays as the record of what was built.
- **Not started.** Delete the story and its epic entry. Author writes it again.
- **In between.** Finish it or stop it first. Its owner decides, one at a time.

An epic that serves a non-goal goes with its stories.


## Authoring epics and stories in conversation

When splitting an approved milestone into epics and stories live with its owner instead of running Author, read [references/author-session.md](references/author-session.md) and [references/mockups.md](references/mockups.md).


## Writing individual stories

For writing, splitting, or reviewing a single story a person approves before build, read [references/story-writing.md](references/story-writing.md).
