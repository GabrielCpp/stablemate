---
name: vertical-slicing
description: "Split an epic or design into end-to-end tracer-bullet stories. Load when ordering or reviewing a story split."
tags: [planning]
---

# Vertical slicing: tracer bullets, not layers

A story earns its place by moving one **user-observable journey step** through the *whole*
stack. "Whole" is whatever this system has: UI to API to storage, CLI to engine to disk,
ingest to model to report.

## Every story is presumed shippable to production

**Every story is presumed to be shipped individually to production on its own.** Never slice
work assuming a later story in the same milestone will hide an unsafe migration, finish a
half-wired screen, or clean up an uncontracted interface before users or traffic hit it.

- **Expand -> Migrate -> Contract:** When a change requires a staged migration or temporary
  public interface evolution, slice it into individually shippable stories where **each
  story updates the live system design (`## Contract`), manuals, and service book to its own
  shippable state**:
  1. **Expand story:** adds the new column/path and any temporary parameter to the public
     interface (documented in `## Contract`) and dual-writes safely in production.
  2. **Migrate story:** switches readers to the new column/path while keeping the old write
     path safely populated for rollback.
  3. **Contract story:** removes the unused old path and drops the temporary parameter from
     both code and `## Contract`.
- **Manual evolution:** Each story leaves every exposed entry point and manual journey
  coherent and usable on its own; later stories evolve the manual cleanly from that live
  state rather than leaving broken controls waiting for a future story.

A story that builds one layer for many future steps is a **horizontal** slice. "The data
model", "all the endpoints" and "the component library" are the usual names. A horizontal
slice costs three things:

- nobody can test it at the boundary of the running system,
- its integration risk moves to whichever story finally connects the layers,
- until that story lands, the epic has spent most of its budget and the actor can do
  nothing new.

## The first story is the walking skeleton

The first story of an epic is the root the other stories depend on. It is the **tracer
bullet**: the thinnest path that lets the epic's actor complete *one* real step of the
journey end to end, however small, in the running system.

- **Thinnest means minimum width at full depth.** One screen with one control, one
  endpoint, one table, one happy path, all of it wired for real. The control calls the
  real endpoint, the endpoint hits the real store, and the result shows where the actor
  stands. Hard-coded breadth is fine. A mocked layer is not. The skeleton exists to prove
  integration, and a skeleton with a fake spine proves nothing about it.
- **The setup rides along.** The project scaffold, the hosting, the schema baseline and
  the CI are work inside the first story, sized to what this one path needs. They are
  never enabler stories that come before it. When the setup feels too big to ride along,
  the skeleton is too wide. Narrow the path and keep the depth.
- **Its acceptance criterion is the actor's step.** The actor completes that step at the
  boundary of the running system, as in any other story.

## Every later story widens the skeleton

Order the stories so that each one **widens** a path that already runs: another journey
step, another entity, the error paths, the polish. Each story ends with the journey longer
or richer than the story before left it. Put one question to every proposed story:

> *After this story is green, what can the actor do that they could not do before?*

When the answer is "nothing yet, but the next story will be easier", the story is a
horizontal slice. Fold it into the earliest story whose journey step needs it.

## What this rules out

- A first story with no journey step of its own, such as "set up the backend", "create
  the data model" or "scaffold the frontend".
- A split ordered by layer: all the storage stories, then all the API stories, then all
  the UI stories. Its first end-to-end moment arrives in the final third.
- A dependency that exists only because "the layer below should be built first". A story
  depends on another when it widens a path that story opened.
- Deferred integration: a story whose deliverable runs only in a test harness, or behind
  a mock of a neighbouring layer that a sibling story builds for real.

## What this leaves open

- A widening story may sit mostly in one layer, when that is where the width is. The rule
  is that each story ends at an observable journey step. It does not ask every story to
  be equally deep.
- A technical enabler is a story when it directly unlocks a named journey step and has a
  boundary someone can observe from outside. Any other enabler rides inside the story
  that needs it.
- The skeleton may be ugly. Unstyled, unvalidated and single-user is fine. Width comes
  in the later stories.
