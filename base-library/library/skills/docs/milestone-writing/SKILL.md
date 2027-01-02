---
name: milestone-writing
description: "Write, review, or live-author milestones, epics, and stories. Load when creating, splitting, grilling, or authoring a milestone or story."
tags: [planning, docs]
applyTo: "**/products/*/milestones/*/**/*.md"
---

# Author milestones

Three levels organize release work:

- **Milestone**: regroups many epics into one release or product outcome under a single release
  gate. It states what the release makes true and which decisions every epic preserves.
- **Epic**: a bundle of related features supporting one capability within a milestone.
- **Story**: a vertically sliced chunk of a feature (or one small self-contained feature)
  delivered in one build, review, and QA pass, **presumed to be shipped individually to
  production**. Each story leaves code, service books, manuals, and system-design contracts
  in a coherent, individually deployable state — including staged **Expand -> Migrate ->
  Contract** stories where Story 1 expands a contract/schema for dual-write, Story 2 switches
  readers, and Story 3 contracts the old path and temporary parameters.

```text
one milestone -> ordered epics -> vertical stories
```

Author cuts the epics and the stories from the milestone. The milestone never cuts stories itself.

[[contract-writing]] is the only writing style of the folder: load it before you write a page,
and take the voice, the shape and the limits of every page from it. This skill says which pages
exist, what each one holds and which headings the tools read.

## The boundary

Write one milestone when all of its scope has one release gate. Phases, layers, migrations
and rollout steps stay inside it. Two parts that can ship and be accepted apart are two
milestones. The reverse test catches one that is too small:

> If this shipped by itself, could a person recognize a finished outcome?

Areas never replace this test. An area is a part of one release, approved with the others.

## The folder (Single Source of Truth + versioned product folders)

A milestone keeps **only** `milestone.md`, `grills/`, and `decisions/` (plus optional `artifacts/`
evidence). Manuals, mockups, feature pages, and system designs live in **one canonical tree**
inside `products/<product>/` and `services/<repo>/systems/` — never duplicated in a parallel tree.

```text
products/<product>/
  manuals/<slug>/
    manual.md                          current active manual (carries `expires_when_done` + `replaced_by` when evolving)
    <next-version>.md                  upcoming version(s) grouped beside `manual.md`
  mockups/<slug>/
    mockup.html                        current active mockup (`<!-- ostler: expires_when_done=... replaced_by=... -->`)
    <next-version>.html                upcoming version(s) grouped beside `mockup.html`
  features/<slug>/
    page.md                            current product rule or domain design page (supports nested `<child>/page.md` sub-pages and `<next-version>.md` siblings)
  milestones/NNNN-<slug>/
    milestone.md                       thin L0 release contract, approved alone
    grills/<topic>.md                  settled grill records
    decisions/<topic>.md               milestone decisions
```

- **Versioned expiration & automatic GC (`ostler gc`):** When a story or epic evolves a manual
  or mockup, place the new version next to `manual.md` (or `mockup.html`) inside its folder and
  set `expires_when_done: <story-or-epic-id>` and `replaced_by: <sibling-filename>` in the
  current file's frontmatter (or top HTML comment `<!-- ostler: expires_when_done=<id> replaced_by=<file> -->`).
  Omit `replaced_by` to delete an expired file when done. When that story or epic completes,
  `ostler gc` (also run automatically on story close) updates `manual.md` / `mockup.html` with
  its replacement and deletes the old sibling file. `ostler doctor` refuses unknown IDs, missing
  replacements, or cycles.
- **Write every Markdown artifact through `ostler` (stdin for full body):** `forbidden-shapes`
  blocks raw `Write`/`Edit` and shell redirects to managed Markdown under `ai-artifacts` so
  frontmatter, links, and milestone registration never drift. Use:
  - `ostler manual create|edit <slug> --services <book>... --milestone <m>` (body on stdin)
  - `ostler feature create|edit <area>/<slug> --title "<t>" --milestone <m>` (body on stdin)
  - `ostler system create|edit <rel-path> --milestone <m>` (body on stdin)
  - `ostler mockup init <slug> --milestone <m>` (creates folder + registers it; **HTML mockups
    inside `mockups/<slug>/` are the only free-form editable surface**)
  - `ostler milestone grill|decision <m> <topic>` (body on stdin)
  - `ostler milestone register|unregister <m> <ref>...` (maintains `materials:` + `## Registered Material` in `milestone.md`)
- **Legacy layouts (`M/target/` and `areas/`):** Existing in-flight milestones using `M/target/`
  or `areas/` remain readable by `ostler` for backward compatibility; never create `M/target/`
  for new milestones (`forbidden-shapes` refuses new `target/` writes).

Four first-class canonical pillars are registered in `milestone.md` (`materials:`):

- **Manuals (`products/<product>/manuals/<slug>/manual.md`)** carry `services: [<book>, ...]`
  frontmatter and `## U<n>.` (or `## <PREFIX>-U<n>.`) use cases. Every use case either starts at
  **App Open -> Real Sign-In (`U0`)** or explicitly chains from a live-played entry journey using
  a **clickable Markdown link with a descriptive caption** (for example,
  `[U0. Sign in from a cold app](../entry-and-session/manual.md#u0-sign-in-from-a-cold-app)` —
  never a bare `U0` or uncaptioned `[U0](...)`), with observable numbered steps and a `**Result:**`
  line. When an active manual evolves across stories, put the upcoming version beside `manual.md`
  and set `expires_when_done` + `replaced_by` in frontmatter.
- **Product feature & domain design pages (`products/<product>/features/<slug-path>/page.md`)**
  follow the same folder-per-page pattern as manuals (with `<next-version>.md` siblings beside
  `page.md` for `ostler gc`), and allow **nested product pages** (for example
  `features/matching/ml-matching-system-design/page.md` with nested
  `features/matching/ml-matching-system-design/dual-space-representation/page.md`). Create and
  edit every product page through `ostler feature create|edit <slug-path> [--version <v>]`
  (body on `stdin`). Rules are cited by manual routes and linked from `services/<repo>/systems/`.
- **Mockups (`products/<product>/mockups/<slug>/mockup.html`)** draw one complete screen per
  screen folder (edited free-form after `ostler mockup init`). Mark each deliverable control/region
  with `data-delivers="<unit>"` (claimed in stories as `mockups/<slug>/mockup#<unit>`), or mark a
  whole-screen redesign with `data-delivers-layout` (`mockups/<slug>/mockup#layout`).
- **System design pages (`services/<repo>/systems/<system>.md` and `<system>/**/*.md`)** hold
  each feature's `## Shape`, public interfaces (`## Contract` with `### \`Type\`` items),
  invariants, and `## Use Cases` linking its manuals, mockups, and product pages so a reader can
  navigate the entire system from the root in Markdown preview.
- **Explicit deletion grammar (`[REMOVE]`):** declare any deleted use case, feature rule, or
  contract item explicitly with `[REMOVE]` (or expire a manual/mockup via `expires_when_done`
  without `replaced_by`) so deletions become first-class deliverable units checked by
  `ostler milestone check-split`.

**One file holds one thing.** A manual flow, a feature rule page, a screen mockup, a system
concept page, a grill topic, or a decision never shares a file with another.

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
## Architecture Decisions
## Non-Goals
## Accepted Tradeoffs
## Pointers
```

The optional keys are `id`, `kind`, `dependsOn`, `sourceItems` and `epics`. `kind: technical` marks
the milestone described in `A technical milestone` below. A page without it is a feature milestone.
Legacy `areas/` milestones also carry `## Areas`; target-only milestones link their `target/` files
under `## Pointers` (and may omit `## Architecture Decisions` or `## Accepted Tradeoffs` when empty).

- **Epics** belongs to ostler. `ostler milestone epics <milestone> <epic>...` writes it and the
  `epics:` key, in coding order. Leave both empty while the milestone is `proposed`.
- **Outcome** opens on who is in what situation today and what it costs them. Then each point is
  one thing the release makes true, numbered: `- R1. <what becomes true for whom>`. Author
  splits the release by these points and refuses a milestone with none. An eighth outcome is a
  case of another one, or a second milestone.
- **Release Boundary** says this is one release and names its gate. It separates what must
  switch over together from what may land before. For UI epics, state the **Walking-Skeleton
  Story 1** slice: Real Sign-In -> Navigation/Route -> Live Target Page backed by real API and a
  live service-book scenario.
- **Architecture Decisions** holds each decision already made as `- D4 (R1, R2). <the choice,
  and the reason that rules out the tempting other one>`. Numbers are unique across the milestone
  and name the outcomes they serve.
- **Non-Goals** names the near outcomes the release leaves out, one point each. A finding that
  serves no outcome lands here too.
- **Accepted Tradeoffs** lists each limit classified `Accepted` during Stage 2 (what the person
  meets, who pays, and the sign that would reopen it).
- **Registered Material** belongs to ostler (`materials:` frontmatter + `## Registered Material`
  relative link table), maintained by `ostler milestone register|unregister` (and auto-updated by
  `ostler manual|feature|system|mockup --milestone <m>`). Author's stories must claim 100% of
  every registered material (`ostler milestone check-split <m>`).
- **Pointers** links `services/<repo>/systems/<system>.md`, `grills/`, and `decisions/`.

The outcomes hold what the owner asked for, and they bound the milestone. Any unit, journey or
decision that serves none is a non-goal until the owner asks for it. The owner widens the release.

A rule that binds the whole release is a point of the release boundary. A rule of one feature stays
in `products/<product>/features/<slug-path>/page.md`.

### Legacy `areas/<area>/` pages

When maintaining an older `areas/` milestone, `areas/<area>/area.md` carries `## User Journeys`,
`## Architecture Decisions`, `## Constraints`, `## Acceptance`, and a closing paragraph, while
`areas/<area>/journeys/<journey-slug>.md` carries `services: [<book>, ...]` frontmatter and links
the manual, design page, and mockup.

### Grills and artifacts

- A **grill** keeps the question, the answer chosen and the reason, so a later reader sees why
  a decision holds. `grills/design.md` holds the assumptions of the design: what was taken as
  true, what was built on it, the evidence, and what to redo when it is wrong.
- An **artifact** is evidence: a measurement, an inventory, a source format. It opens by saying
  what it answers and for whom. One that a later design replaced is deleted, never kept beside
  it, because the history holds it. Its raw rows, code, or layouts sit under `Pointers`.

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

## 2-Lane oversight & 5-Stage manual-first authoring spine

One owner enters one of **two lanes** and keeps human oversight at **L0 (Decision Board)** while
detail stays pull-on-demand at **L1–L3**:

- **Feature Lane** — runs the 5-stage manual-first loop below and interrupts the owner at **only 2
  mandatory gates** (Gate 1 after Stage 1, Gate 2 at Stage 5), plus escalation-only interrupts on
  `S_0` reversals, unranked conflicts, or 3-round `[[step-back]]` circuit breakers.
- **Improve / Fix / Perf Lane** — for defects, performance, or technical debt:
  1. Red Loop & Share Profile (`[[isolating-causes]]`)
  2. Origin & Lever (`[[root-cause]]`, `[[find-levers]]`)
  3. Bounded Iteration (`[[pursue-goal]]` / `[[perf-tune]]` + `[[step-back]]` every 3–5 tracks)
  4. Lock Regression (technical milestone or service-book test)

**Push L0, Pull L1–L3.** Present an **ephemeral L0 Gate Card** (never committed as a shadow file
beside `milestone.md`). The owner pulls **L1** (`diff(S_0, M/target)` / target units), **L2** (one
`contract-writing`-checked page), or **L3** (`artifacts/` raw grill logs) only when L0 surfaces a
tension.

| Stage | Altitude | Owner produces | Fresh-context read-only challengers | Human oversight |
| --- | --- | --- | --- | --- |
| **1. Frame & Value** | Intent (L0) | Draft `milestone.md`: `Outcome` (`R1..Rn`), `Release Boundary`, `Non-Goals`, simplifying assumptions — grounded in `ostler search` of shipped `S_0`. | Value & Lever Critic (`[[vet-proposal]]`, `[[find-levers]]`, `[[brainstorm]]`) -> `keep / reshape / drop / escalate`. | **Gate 1 (Mandatory, ≤15 lines):** lock `R1..Rn`, Non-Goals, and escalated tradeoffs before design starts. |
| **2. Manual-First Journeys, Rules & Limits** | Behaviour, Law & Production Safety (L1+L2) | 1. QA-playable `products/<p>/manuals/<slug>/manual.md` via `ostler manual create --milestone <m>` (`## U<n>.`, captioned links, observable steps, `Result:`, `services:`) **first**.<br>2. `products/<p>/features/<area>/*.md` via `ostler feature create --milestone <m>` strictly cited by routes.<br>3. State×action matrix (`[[hold-every-case]]`). | 1. **Cold-Start Walkthrough Critic** (`[[self-grill]]`: `U0` Auth -> Nav -> Empty -> API/DB -> Reload -> Handoff).<br>2. **Blind Rival Simplifier** (architectural milestones only).<br>3. **Feature-Only Griller** (`product-grill`, zero code access).<br>4. **3× Small-Model Manual Travelers**.<br>5. **6-Lens + Production Readiness Critic** (`Carried / Designed / Inherited / Accepted`). | Autonomous — interrupts owner only on `Owner` verdict (`S_0` reversal, unranked conflict, or 3-round `[[step-back]]`). |
| **3. Visual Surface & Screen-Trace** *(auto-skipped for non-UI)* | Screens (L2) | Initialize each screen via `ostler mockup init <slug> --milestone <m>` and edit `products/<p>/mockups/<slug>/mockup.html` free-form with `data-delivers="<unit>"` or `data-delivers-layout`. | 6. **Evidence-Backed PM Mockup Critic** (rendered screenshots + 3–5 real competitor docs -> `keep / rename / move / merge / cut`).<br>7. **Fresh Screen-Trace Reader** (`untraced: 0`). | Autonomous (escalates only on `Owner` cuts or missing controls). |
| **4. System Architecture & Technical Specs** *(when backend, AI/ML, algorithms, or code shape change)* | Technical & code shape (`services/<repo>/systems/`) | Author domain-named multi-page design trees (`products/<p>/features/.../ml-matching-system-design.md` + sub-pages via `ostler feature create`, never `how-*`) passing the 4-question reviewer bar, apply the 4-piece experimentation pattern for uncertain algorithms/models, and author `services/<repo>/systems/` via `ostler system create --milestone <m>` (`## Shape`, `## Contract`, `## Use Cases` linking manuals, mockups, and product pages) with `[[decompose]]`. | 8. **Technical & Algorithmic Architecture Critic** (`[[self-grill]]` + 4-question reviewer bar + non-hardcoding check).<br>9. **Decompose & Receivers Check** + `ostler milestone check-docs` + cold reader per changed page. | Autonomous (surfaces new design words and technical tradeoffs at Gate 2). |
| **5. Join & Final Approval** | Whole-release coherence | Run `ostler doctor`, `ostler milestone check-docs <slug>`, `check_page.py`, `design_tree.py check`, and review `milestone.md` `## Registered Material`. | 10. **Cold Reader** (small model reads `milestone.md` alone).<br>11. **Join Griller** (shared records, words, cross-flow handoffs, system-to-feature seams). | **Gate 2 (Mandatory, ≤20 lines + screenshots):** Ephemeral L0 Approval Card. Owner sets `status: approved`. |

**Altitude escalation:** Stage 3 or Stage 4 never patches around a missing rule — it sends a
three-line upward amendment to Stage 1 or Stage 2. Any challenger failing three rounds triggers
`[[step-back]]`.

## L0 Gate Card format (ephemeral — never commit)

Compute Gate Cards directly from `milestone.md` and `target/` when asking the owner for a decision.
Never commit a parallel summary file beside `milestone.md`.

### Gate 1 Card (≤15 lines, after Stage 1)

```text
GATE 1 — <milestone slug>: <title>
Problem: <1 sentence: who meets what today and what it costs>
Outcomes:
  - R1. <observable outcome>
  - R2. <observable outcome>
Release Boundary: <single release gate + Story 1 walking-skeleton journey>
Non-Goals: <comma-separated exclusions>
Escalated Tradeoffs: <none | 1 line per keep/reshape/drop/escalate question>
Decision: Approve scope & R1..Rn to enter Stage 2? (Pull L1: milestone.md)
```

### Gate 2 Approval Card (≤20 lines + target screenshots, at Stage 5)

```text
GATE 2 — <milestone slug>: <title>
Outcomes: R1..Rn (<1-line summary>)
Diff(S_0 -> M/target):
  - Manuals: <+N new, ~M modified, -K [REMOVE] use cases>
  - Features: <+N rule sections, -K [REMOVE]>
  - Mockups: <screen list & data-delivers units, or "none (non-UI)">
  - Systems: <+N technical/algorithmic sections, -K [REMOVE], or "none">
Cold-Start Reachability: PASS (<U0 -> nav -> target -> reload verified across all U<n>>)
Accepted Limits: <1 line per Accepted tradeoff from Stage 2, or "none">
S_0 Reversals: <none | each reversed behaviour + decision>
System Changes: <none | new design words / target/systems/ budgets / Rung 3-5 shifts>
Challengers: Cold-Start PASS | Rivals <N kept/skipped> | Grill 0 open | Travelers 3/3 | Lenses+Prod PASS | Mockups+Trace <PASS/skipped> | Tech/Algo <PASS/skipped> | Cold-Reader PASS | Join PASS
Decision: Set status: approved? (Pull L1: target/ | L2: <page> | L3: artifacts/self-grill.md)
```

## Complex feature design pages and experimentation

When a feature involves complex domain logic, ranking/ML, AI runtimes, or empirical uncertainty,
a single terse bullet list is never enough for review or implementation:

- **Domain-named multi-page trees (never `how-*.md`):** Name the overview page after the domain
  system (for example `ml-matching-system-design.md` or `on-device-llm-system-design.md`) and
  spread deep mechanics across focused sub-pages linked from the overview so every page stays
  readable in a Markdown previewer from the root.
- **Four-question reviewer bar:** Handing the overview page (and its sub-pages) to a fresh
  reviewer must let them state all four without reading code:
  1. **Business Goal** — why this exists for the product and business.
  2. **Concrete Tangible Outcome** — observable results with numbers and promotion/acceptance bars.
  3. **Dimensions of the Problem** — the competing forces, constraints, privacy/cost/latency/cold-start
     axes, and failure modes.
  4. **Mechanism** — how the system actually works end-to-end (math, worked examples, state
     transitions, and tradeoffs).
- **Four-piece experimentation pattern (for features with empirical uncertainty):** Never
  hardcode tunable weights, thresholds, prompts, or model identities in code, and keep
  experiment knobs operator-configured (never user-selectable UI pickers unless the product
  explicitly asks for one):
  1. **Declarative experiment artifact (`Recipe` / `Manifest`)** loaded from startup-validated
     config behind a `*Provider` port so swapping variants needs zero code changes or app releases.
  2. **Pluggable strategy or engine port** (`Open/Closed`) so adding Variant B adds one adapter
     and one config entry without editing the pipeline.
  3. **Offline benchmark harness (`eval`)** replaying fixed realistic fixtures/dialogues against
     any candidate variant before live users ever see it.
  4. **`off | shadow | active` rollout + PII-free audit telemetry** proving lift on north-star
     metrics without regressing safety, latency, or fairness guardrails before promotion.

## Ready gate

- `ostler doctor` reports no error on the milestone (`milestone.md`, registered materials, valid
  `services:` books, valid `expires_when_done`/`replaced_by` links, zero dangling links, no `Open Decisions`).
- `ostler milestone check-docs <milestone>` exits 0: crawling Markdown and HTML links from the root
  (`milestone.md` and linked `services/<repo>/systems/<system>.md`) reaches every registered
  material and proves **each feature has at least 1 manual, at least 1 product page, a `## Shape`,
  and a public interface (`## Contract`)**.
- `[design-guard]` and `file-length` policies are configured in `.agent-checks.toml` before
  `workhorse-coder` launches so agents cannot bypass domain abstractions or grow god-classes.
- The page check of [[contract-writing]] (`check_page.py`) exits 0 on `milestone.md` and every
  registered Markdown page, and `milestone.md` passes its cold reader.
- The **Cold-Start Walkthrough Critic** (`[[self-grill]]`) passes with zero unbroken reachability
  seams, and the **Technical & Algorithmic Architecture Critic** passes on every system design page
  with zero critical flaws.
- The owner sets `status: approved` after reviewing the Gate 2 L0 Approval Card (silence is not
  approval).
- Once Author (or a live session) splits the milestone into epics and stories,
  `ostler milestone check-split <milestone>` exits 0 (**100% claiming of every registered material**
  in `milestone.md` — every manual step, feature section, mockup `data-delivers` unit, and system
  `## Contract` item — with zero step collisions and valid contiguous step-prefix dependencies).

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
