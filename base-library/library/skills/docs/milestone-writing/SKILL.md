---
name: milestone-writing
description: "Writing the milestone folder the workhorse Author workflow reads: milestone.md, grill records, mockups and the ready gate. Load when creating, converting, reviewing or grilling a milestone, or judging if one is ready for Author."
applyTo: "**/products/*/milestones/*/milestone.md"
tags: [planning, docs]
---

# Author milestones

A milestone is the durable source contract for one release outcome:

```text
one milestone -> ordered epics -> vertical stories
```

It tells Author what the release must make true and which decisions every decomposition
must preserve. It does not perform the decomposition itself. Epics group coherent user
journeys in coding order. Stories are the vertical increments that deliver them.

## The altitude

A milestone is prose a person reads in a few minutes. It states the concepts, the aspiration,
the features and the intent of a release: what changes for whom, and why. Write it in the
product's words, as a short brief to the owner.

The detail lives one level down. Button text, labels, screen states, counts, timings, query
shapes, file layouts and rule ids go into the manuals, the mockups and the system design book, and
the milestone links them in one line. A sentence that only a story writer needs belongs there.
A milestone longer than two screens holds detail that belongs one level down.

## The boundary

Write one milestone when all of its scope has one release gate. Internal phases,
architecture layers, migrations, and rollout steps stay inside that milestone as epics or
stories. If two parts can ship, be accepted, and be declared done independently, they are
two milestones.

The reverse test catches a milestone that is too small:

> If this shipped by itself, could a user or operator recognize a completed product
> outcome?

If the answer is "no, but it prepares the next milestone," it is implementation work inside
a larger milestone.

## Folder contract

A milestone is a folder, `<artifacts>/products/<product>/milestones/NNNN-<slug>/`. `ostler create milestone` makes it and `ostler path milestone <slug>` prints it. The four-digit number carries the
milestone's order. An epic folder carries no order: it is named by the epic's id. `ostler create milestone <slug> "<title>"` picks the
next number and mints the id. The bare slug still names the milestone in every command. A folder
with no number is a doctor warning that prints the `git mv` that numbers it. A flat
`milestones/<slug>.md` file is a doctor error.

```text
milestones/NNNN-<slug>/
  milestone.md          required
  grills/<topic>.md     optional, one recorded grill tree per topic
  mockups/<journey-slug>.html   optional, one per journey that changes a screen
  artifacts/            optional, anything
```

`ostler doctor` reads `milestone.md` and the mockup file names. It does not load `grills/`
or `artifacts/`, so those files need no frontmatter.

`milestone.md` carries this frontmatter and these sections:

```markdown
---
type: milestone
title: Local Formula and Report Engine
status: proposed
---

# Local Formula and Report Engine

## Epics

## Outcome

## Release Boundary

## User Journeys

## Architecture Decisions

## Constraints

## Acceptance

## Non-Goals
```

Every section above needs prose, except `## Epics`. `## Compatibility Sources` is optional.
Add it for a rewrite, migration, or parity release, and omit it for new work. The optional
frontmatter keys are `id` (defaults to the folder name), `dependsOn`, `sourceItems` and
`epics`.

Ostler owns `epics:` and `## Epics`, so leave both empty while the milestone is `proposed`.
The epic split sets them with `ostler milestone epics <milestone> <epic>...`, in coding order.
Ostler stores each epic by its id under `epics:` and writes one line per epic under
`## Epics`: its title and its id, which is also its folder's name. That section is how a reader of the milestone
sees which epics deliver it. Never edit either by hand. A list written by name, or a section
that no longer matches the list, is a doctor error once the milestone is `approved`.
`ostler milestone epics <milestone>` with no epic moves an old list onto ids and rewrites the
section.

`## Architecture Decisions` records only decisions already made. A `## Open Decisions`
section is a doctor finding, so settle each decision into the right section and delete the
heading before approval.

Status vocabulary:

| Status | Meaning |
| --- | --- |
| `proposed` | Being researched or reviewed. Author must not consume it yet. |
| `approved` | Release boundary and decisions are settled. Ready for Author. |
| `authored` | Author produced valid epics and stories from it. |
| `delivered` | The milestone passed and the release outcome is available. |
| `superseded` | Another named milestone replaced this contract. |

Exactly one milestone in a docs root is `approved` at a time. Only the workflow advances
`approved` to `authored`, and only release completion advances it to `delivered`. A writer
may set `proposed` and, after explicit human approval, `approved`.

## What each section carries

### Outcome

State the change a person sees in two or three short paragraphs: what is wrong today, what
becomes possible, and why it matters. Write the request's intent in your own words. Do not
quote it or tag its lines. Name the system boundary, not the implementation sequence.

The request bounds the milestone. Every journey, decision and acceptance line serves a part of
it. A design method that finds more, such as a limit the product already has, puts it under
Non-Goals instead of growing the release. The owner widens the release. A writer does not.

### Release Boundary

Say explicitly that this is one milestone and name the gate that makes it complete.
Separate what must coexist at cutover from work that may land incrementally. If the first
story has a mandatory walking-skeleton shape, state the one end-to-end journey it proves.
Do not list setup stories.

### User Journeys

Use one `###` section per journey. Each journey starts with a services bullet:

```markdown
### Sign in with a code

- services: web-app, api-service
```

The bullet lists the books under `services/` that the journey goes through. Doctor
rejects a journey with no bullet and a book that does not exist.

Then one short paragraph tells the journey: who the person is, what they set out to do, what
they do, and what they have at the end. Mention a failure only when the release changes how
the person meets it. Steps, screen states and exact wording go into the manual and the
mockup.

A journey that changes a screen may carry a mockup at `mockups/<journey-slug>.html`.
The story author reads it when present, and doctor does not require it. The journey slug
is the heading lowercased, with every run of non-alphanumeric characters replaced by `-`
and the edges trimmed, so `Sign in with a code` becomes `sign-in-with-a-code`.

Author also requires a story-local mockup for each story that lists such a book in its
`services`. A story whose mockup fails is blocked, and the completion gate lists it with the reason.

### Architecture Decisions

Record choices that materially constrain more than one epic: ownership boundaries,
trusted and untrusted components, data placement, protocol shape, compatibility policy,
and retirement and cutover rules. Each decision is one or two sentences: the choice and the
reason that stops Author from choosing the tempting wrong alternative. The mechanics go into
the system design page or the manual.

Do not turn this section into a proposed file tree, class list, endpoint inventory, or task
sequence. Those are planning outputs downstream of the milestone.

### Compatibility Sources

Name the behavioral oracle first. Then name the code, fixtures, running systems,
screenshots, or prior attempts that provide evidence. Distinguish reusable techniques from
accidental behavior. Known defects in a reference implementation are decisions to resolve
against the oracle, not behavior inherited by silence.

Every external path or URL must be reachable by the Author run. If the source sits outside
the target checkout, include that checkout in the run's workspace or copy durable,
license-compatible fixtures into the target repository. A path the workflow cannot read is
not evidence.

### Constraints

List hard rules that every epic and story must preserve. A constraint earns a line when a
plausible implementation would violate it: no schema changes, one authorization boundary,
offline behavior, exact arithmetic, bounded resource use. Generic engineering advice stays
out.

### Acceptance

Define the milestone gate in observable terms, one line per outcome, in the person's words.
Cover every journey and every cross-cutting decision, including cutover and removal. A line
says what a reviewer can see in the running system, not which classes or files exist, and
not the fixture or the exact text that proves it.

Do not pre-write story acceptance criteria. Several stories may contribute evidence to one
milestone line, and Author decides where each line lands.

### Non-Goals

Name tempting adjacent outcomes that this milestone deliberately does not deliver. A
non-goal must narrow a realistic interpretation of the outcome. Do not catalogue unrelated
features.

Two kinds of line land here from the design, each in one short line. An **accepted
tradeoff** names a limit the person still meets. A **found, not taken** line names something
the design found that serves the person and no part of the request. The owner reads both
before approval and moves a line into the release by asking for it. The reason and the sign
that would reopen a line stay in `grills/design.md`.

## Grill records

The session writes each settled grill tree into `grills/<topic>.md`. A record keeps the
questions asked, the answers chosen and the reason, so Author and later readers can see why
a decision holds. The record is plain markdown. Epic splitting reads the folder, so a
decision that matters to decomposition belongs in `milestone.md` as well.

A grill on a milestone files here, and the milestone's sections hold what it decided. A decision
that still binds once this release is delivered is a product page too, filed as the filing
reference of [[ostler-book]] says.

`grills/pm.md` is the exception. The PM writes it as its ledger of answers to the writers' gaps.
The human may edit it, and an edit overrules the PM's answer. Do not file a grill topic under that name.

## Design links

The design of a system lives in its system design book, the `systems/` folder beside the repository's service books, which `ostler path systems` prints. `milestone.md` links the pages its journeys rest on, as a relative path to `<system>.md` in that folder or to a page under that system's folder. Doctor checks that every relative link in `milestone.md` resolves to a file, and the epic split reads the pages it links.

## A milestone authored before its design

Stories written before the pages name parts the design may not hold, so they are rewritten and
not patched. Take the milestone back to `proposed` and run the session order from step 3. Then
sort every story it already has:

- **Passed QA.** The story stays as the record of what was built. The design pages state what
  that code does, and section 5 of decompose says where it does not match.
- **Not started.** Delete the story and its epic entry. Author writes it again from the pages
  once the owner approves the milestone.
- **In between.** Finish it or stop it first. A story half built against no design is decided
  by its owner, one at a time.

An epic that serves a non-goal goes with its stories. Done when `ostler doctor` reports no
finding for the milestone and no unstarted story predates the pages it links.

## What stays out

- **No hand-written epic or story list.** Author owns decomposition and coding order, and
  ostler writes the `## Epics` section from it.
- **No implementation checklist.** A bullet such as "create the bucket" is not a release
  outcome and biases Author toward horizontal stories.
- **No multiple release phases.** MVP, phase two, and later release gates are several
  milestones. Split them into folders.
- **No story-spec material.** Per-story plans, reviews, QA plans, and evidence belong in the
  story's spec folder (`ostler path spec <story>`) after Author has written the story.
- **No detail below the intent.** Labels, states, numbers and rule ids belong to the manuals,
  the mockups and the system design book.
- **No scope the request did not name.** A journey or an epic that serves no part of the request
  is a non-goal until the owner asks for it.
- **No unresolved choice disguised as flexibility.** "Use Datastore or Cloud Storage" is an
  open decision. Settle it with the owner before the milestone leaves `proposed`.

## Session order

1. Write `milestone.md` from research on the current journey, target behavior, reference
   implementations, and deployment boundary. Every compatibility claim cites reachable
   evidence.
2. Grill it. Record each settled tree in `grills/<topic>.md` and fold the decisions into the
   sections they belong to.
3. Run decompose where a design is needed. It writes the system design book. Link the pages it
   changed from `milestone.md`. Its result holds three things no page holds, and each gets a
   place Author reads:
   - the first slice goes to `## Release Boundary`, as the one journey the first story proves;
   - each thing the change lets go, and each claim it rejected, is a line of `## Non-Goals`;
   - each assumption goes to `grills/design.md`: what was taken as true, what the design does
     because of it, the evidence, and the pages to redo when it is wrong.
4. Write a mockup for each journey that changes a screen, at
   `mockups/<journey-slug>.html`.
5. Run `ostler doctor` and fix every milestone finding.
6. Present the milestone to the owner. Explicit approval sets `status: approved`. Silence
   is not approval.

## Ready gate

A milestone is ready when `ostler doctor` reports no milestone finding for it:

- every required section has prose;
- no `## Open Decisions` section remains;
- every relative link resolves;
- every journey has a services bullet that names existing books;
- once Author ran, every epic is listed by id and `## Epics` matches the list;
- `status` is `approved` by the human owner, and no other milestone is `approved`.

Doctor reports these as warnings while the milestone is `proposed` and as errors once it is
`approved`, `authored` or `delivered`. Author runs the same check when it loads the
approved milestone and refuses to start on any error. It is a decomposer, not the authority
that invents the release boundary it is asked to decompose.
