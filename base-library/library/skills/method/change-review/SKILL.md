---
name: change-review
description: "Load before reviewing any code diff or pull request, or when judging review comments. Runs generic structural passes across the diff and its direct blast radius while protecting cohesive refactors from micro-slicing."
tags: [standards, review]
---

# Change review

A line-by-line reading of a diff misses two classes of failure. The first class hides one hop outside the edited lines: an unguarded request key, a broken twin handler, an orphaned listener in the file that gave up state, or a lossy enum round-trip. The second class comes from misguided review feedback: punishing cohesive refactors, demanding micro pull requests, or trading root-cause design for a symptom patch.

This skill checks the change across its direct blast radius and holds every finding against long-run code health. It names no language, framework or product. Repository skills and project memory supply local rules.

## Scope of the review

Start from `git diff --stat` and the changed hunks, then read one hop outward wherever the change moves a contract:

- Read every direct caller when a function signature, error text, return shape or default changes.
- Read symmetric counterparts in the same module or workspace when the diff fixes a flaw, tightens a check or updates build and test flags: create and delete, provision and deprovision, sibling packages, and CI versus local runner branches.
- Read the full file of any component or module from which state, listeners or helpers were extracted.
- Search the whole tree for every switch, map, serializer and test table over any enum, union, capability or status the diff adds or reinterprets, and name every switch or helper in the handler chain that omits the new variant.

Unrelated pre-existing defects outside that blast radius stay out of scope. Defects inside that blast radius belong to this review even when their line was not edited.

## Ten checks

Run every check that applies to what the diff touches. Skip checks whose surface does not appear in the change.

### 1. Diff hygiene and invariant comments

Scan the file list of the diff before reading logic. Flag stray scratch files, local tool configs, build outputs or debug artefacts that entered the commit by mistake. Inspect deleted comments near persistence, concurrency or wire-format code. Flag a deleted warning when the underlying hazard still exists in the code. Flag a comment beside changed code that states a rule the code breaks, such as a default said to apply in one environment that applies in all of them. Flag an error wrap that repeats context the callee already adds, so the message names the same operation twice.

### 2. Trust boundary and caller binding

List every datastore read, datastore write or external call keyed by a field from the request or message. Authentication alone never proves ownership of a requested identifier. Name the check that binds that specific identifier to the caller's tenant, account, facility or user scope before the read or write runs. Flag two subtler leaks as well: a check that runs after an unscoped read already executed, and distinct error codes for missing items versus unauthorized items that let a caller probe which identifiers exist.

### 3. Authorization completeness and least privilege

Inspect every handler, route or capability map the diff adds or changes:

- Verify every branch of a switch, union or action dispatch runs a permission check, and verify the default branch denies.
- Verify the check is as narrow as the action and resource type rather than an any-of check across types.
- Verify mutations validate permissions only on fields or roles that changed when callers with narrower privileges may edit other fields on the same record.
- Verify edge or gateway checks match the downstream service's check for the same action.

### 4. Idempotency and redelivery

Inspect every queue, stream, event or webhook handler the diff touches. Name the datastore guard that makes duplicate delivery harmless, such as a conditional write, uniqueness constraint, version check or idempotency record in the same transaction. Then trace a second delivery after live state moved, such as a flipped feature flag, a completed downstream step or an updated field. Flag any decision recomputed from live mutable state on redelivery instead of read from the stored record.

### 5. Forward compatibility and lossy round-trips

Trace every parser, enum mapper and serializer on stored records and wire payloads through a full read-modify-write cycle. Ask what happens when a record contains a variant written by a newer release or custom extension that this code does not recognize. Inspect untouched read or projection mappers as well whenever the change starts persisting or accepting new variants for the first time, because a pre-existing default fallback that previously never ran now becomes a live round-trip bug. Mapping unknown values to an unspecified sentinel, null or empty default and writing the record back destroys stored data silently. Require preserving unknown values verbatim, omitting unmapped values cleanly, scoping updates to owned fields, or failing before mutation.

Trace values the previous release already stored as well: saved sessions, cached ids, persisted preferences and query parameters. When the change starts comparing a stored value with an identifier in a new format, such as an alias against a canonical id or a display name against a key, a value saved by the old release no longer matches and the user meets a prompt, a reset or a duplicate they never met before.

### 6. State lifecycles, interrupted transitions and failure causes

Trace every state flag, controller, subscription and timer across interrupted, repeated and concurrent sequences:

- Walk rapid open-close-open actions, toggle calls during closing animations where an underlying open property stays true until teardown finishes, component unmount mid-request, duplicate startup calls, and account or tenant switches.
- Flag boolean latches that shadow a widget or controller's own state machine and reset only when an animation or transition completion event fires. Reduced-motion settings, hidden elements and interrupted transitions skip completion events, so no third-party library source is required to confirm the lockup.
- Walk two overlapping calls of every async method that writes shared state after an await. When a newer call can start while an older one waits, the older call's late write must check that it is still current before it lands. Otherwise a superseded request overwrites the newer one's state.
- Walk every cached, memoized or keep-alive value derived from a flag, session, tenant or account. Name the event that recomputes it when that input changes. A value read once and kept for the process lifetime stays wrong after a flag flip, a logout or a tenant switch.
- Verify every reference to a context, ref or widget used after an await checks that its owner is still alive.
- Verify a selection, cursor or key held in state names the item by its value or id. A position into a list that can reload, filter or reorder points at a different item, or none, after the list changes.
- Verify startup, restore and recovery flows validate credentials, expiry and account state before rejecting empty permissions or capabilities, so expired sessions never collapse into the wrong failure reason.
- Check concurrency fixes against [[testing-races]] when available.

### 7. Extraction and relocation leftovers

Inspect both ends whenever the diff extracts a shared helper or moves responsibility between components:

- Read every caller of an extracted helper and verify its error messages, log context, defaults and preconditions fit all callers rather than naming the single caller it came from.
- Read the full source of any component or wrapper that handed responsibility elsewhere and verify no orphaned controller instance, event listener, subscription or dead prop remains mounted.

### 8. Hot-path I/O and amplification

Check the execution frequency of every added datastore read, network call or synchronous file access. Flag lookups placed inside auth interceptors, session refreshers, request middleware, render paths or loops when token claims, already-loaded records or batch queries supply the same fact without per-request amplification.

### 9. Reuse and single source of truth

Search the repository by identifier, domain terms and function shape whenever the diff adds a helper, constant, validator, mapper or UI primitive. Flag duplicated logic or parallel state representations and name the existing symbol the change should reuse. Two derivations of the same displayed value, such as a label built one way on a list and another way on a detail view, are a defect as well as a duplicate when an input exists where they disagree.

### 10. Test strength and portability

Evaluate what each added or edited test proves:

- Verify every acceptance criterion has a test that fails without the production change.
- Flag assertions that check subset inclusion where exact set equality is needed to catch over-grants or extra items.
- Flag tests that delete baseline happy-path coverage when adding race or edge-case tests.
- Flag end-to-end tests coupled to production-only bundle paths, build artefacts or timing sleeps that skip or fail against a local development server.
- Verify every fake, stub server or test double the diff adds or edits honours the real contract for each parameter the tests pass. A fake that filters items but reports the unfiltered total, ignores paging or skips validation lets broken callers pass.
- Flag test edits that weaken an assertion or mock out the unit under test to make broken behaviour pass.

## Restraint and long-run code health

Good review protects the codebase from both defects and fragmentation. Apply [[whole-first]] and [[root-cause]] before reporting structural criticism or acting on external review comments:

- **Never punish cohesive cleanup.** Helper extractions, type cleanups and root-cause simplifications inside modules the change already touches reduce tech debt, whether stated in `## Non-Functional Acceptance Criteria` or done to keep the touched module clean. Never flag them as out of scope and never ask to split them into micro pull requests or separate stories unless they introduce a behavioural bug. When `## Non-Functional Acceptance Criteria` names a refactoring, consolidation, compatibility or performance bar, verify the change delivers it cleanly.
- **Prefer root-cause fixes over symptom patches.** When a defect sits in code the change reshapes, recommend fixing the cause cleanly in place rather than adding a special-case branch, a boolean guard or a micro follow-up ticket.
- **Verify external comments before acting.** Treat any human or automated review comment as a claim to test against the code, runtime rules and sibling repositories. Reject suggestions that rest on a false premise, break a boundary or trade clean structure for smaller diff line counts.
