# Readers

One section per reader of [change-review](../SKILL.md). A reader receives its own section whole and runs every check in it that the diff gives a surface to.

## Logic

Always runs. This reader takes no checklist. It runs the changed code.

- For each function, handler or query the diff adds or changes, state what it must return or do, from the intent of the change and from its callers.
- Run it by hand on concrete values: the ordinary case, each boundary of each condition, the empty and the missing input, the largest input, and each error path. Write the value each changed line produces.
- Report every input where the outcome differs from what the caller or the intent needs: an inverted or off-by-one condition, a wrong operator or variable, a swallowed or mislabelled error, a missing await, a default that hides a failure, a branch that can no longer be reached, a value computed and never used.
- For each condition, option list, validation or fallback the diff changes, run it at the base and at the head. A caller or a value that worked at the base and fails at the head, when the change does not mean it to, is a candidate.

## Boundaries

### Trust boundary and caller binding

List every datastore read, datastore write or external call keyed by a field from the request or message. Authentication alone never proves ownership of a requested identifier. Name the check that binds that specific identifier to the caller's tenant, account, facility or user scope before the read or write runs. Flag two subtler leaks as well: a check that runs after an unscoped read already executed, and distinct error codes for missing items versus unauthorized items that let a caller probe which identifiers exist.

### Authorization completeness and least privilege

Inspect every handler, route or capability map the diff adds or changes:

- Verify every branch of a switch, union or action dispatch runs a permission check, and verify the default branch denies.
- Verify the check is as narrow as the action and resource type rather than an any-of check across types.
- Verify mutations validate permissions only on fields or roles that changed when callers with narrower privileges may edit other fields on the same record.
- Verify edge or gateway checks match the downstream service's check for the same action.

## Stored and delivered data

### Idempotency and redelivery

Inspect every queue, stream, event or webhook handler the diff touches. Name the datastore guard that makes duplicate delivery harmless, such as a conditional write, uniqueness constraint, version check or idempotency record in the same transaction. Then trace a second delivery after live state moved, such as a flipped feature flag, a completed downstream step or an updated field. Flag any decision recomputed from live mutable state on redelivery instead of read from the stored record.

### Forward compatibility and lossy round-trips

Trace every parser, enum mapper and serializer on stored records and wire payloads through a full read-modify-write cycle. Ask what happens when a record contains a variant written by a newer release or custom extension that this code does not recognize. Inspect untouched read or projection mappers as well whenever the change starts persisting or accepting new variants for the first time, because a pre-existing default fallback that previously never ran now becomes a live round-trip bug. Mapping unknown values to an unspecified sentinel, null or empty default and writing the record back destroys stored data silently. Require preserving unknown values verbatim, omitting unmapped values cleanly, scoping updates to owned fields, or failing before mutation.

Trace values the previous release already stored as well: saved sessions, cached ids, persisted preferences and query parameters. When the change starts comparing a stored value with an identifier in a new format, such as an alias against a canonical id or a display name against a key, a value saved by the old release no longer matches and the user meets a prompt, a reset or a duplicate they never met before.

## State and lifecycles

### State lifecycles, interrupted transitions and failure causes

Trace every state flag, controller, subscription and timer across interrupted, repeated and concurrent sequences:

- Walk rapid open-close-open actions, toggle calls during closing animations where an underlying open property stays true until teardown finishes, component unmount mid-request, duplicate startup calls, and account or tenant switches.
- Flag boolean latches that shadow a widget or controller's own state machine and reset only when an animation or transition completion event fires. Reduced-motion settings, hidden elements and interrupted transitions skip completion events, so no third-party library source is required to confirm the lockup.
- Walk two overlapping calls of every async method that writes shared state after an await. When a newer call can start while an older one waits, the older call's late write must check that it is still current before it lands. Otherwise a superseded request overwrites the newer one's state.
- Walk every cached, memoized or keep-alive value derived from a flag, session, tenant or account. Name the event that recomputes it when that input changes. A value read once and kept for the process lifetime stays wrong after a flag flip, a logout or a tenant switch.
- Verify every reference to a context, ref or widget used after an await checks that its owner is still alive.
- Verify a selection, cursor or key held in state names the item by its value or id. A position into a list that can reload, filter or reorder points at a different item, or none, after the list changes.
- Verify startup, restore and recovery flows validate credentials, expiry and account state before rejecting empty permissions or capabilities, so expired sessions never collapse into the wrong failure reason.
- Check concurrency fixes against [[testing-races]] when available.

## Structure

### Diff hygiene and invariant comments

Scan the file list of the diff before reading logic. Flag stray scratch files, local tool configs, build outputs or debug artefacts that entered the commit by mistake. Inspect deleted comments near persistence, concurrency or wire-format code. Flag a deleted warning when the underlying hazard still exists in the code. Flag a comment beside changed code that states a rule the code breaks, such as a default said to apply in one environment that applies in all of them. Flag an error wrap that repeats context the callee already adds, so the message names the same operation twice.

### Extraction and relocation leftovers

Inspect both ends whenever the diff extracts a shared helper or moves responsibility between components:

- Read every caller of an extracted helper and verify its error messages, log context, defaults and preconditions fit all callers rather than naming the single caller it came from.
- Read the full source of any component or wrapper that handed responsibility elsewhere and verify no orphaned controller instance, event listener, subscription or dead prop remains mounted.

### Hot-path I/O and amplification

Check the execution frequency of every added datastore read, network call or synchronous file access. Flag lookups placed inside auth interceptors, session refreshers, request middleware, render paths or loops when token claims, already-loaded records or batch queries supply the same fact without per-request amplification.

### Reuse and single source of truth

Search the repository by identifier, domain terms and function shape whenever the diff adds a helper, constant, validator, mapper or UI primitive. Flag duplicated logic or parallel state representations and name the existing symbol the change should reuse. Two derivations of the same displayed value, such as a label built one way on a list and another way on a detail view, are a defect as well as a duplicate when an input exists where they disagree.

### Shapes that break on the next edit

Read each function, branch and literal the diff adds for code that works today and fails silently when a neighbour changes. Each of these is a finding even though no input breaks it now:

- Control flow that reads text built for people, such as a switch or comparison over a log line, a display string or a formatted message. Rewording the text skips the branch with no error. Require typed values or flags, and a default branch that fails loudly.
- A value that differs between environments written as a literal: a host, domain, URL, port, account or bucket. A run in another environment prints or reaches the wrong place. Require deriving it from the environment setting the program already reads, with the fixed part as a named constant.
- An error message that formats an error under a condition where it can be nil, such as `err != nil || other`. The second cause prints a nil error and hides what failed. Require one message per cause.
- A call whose effect another mechanism already provides, such as a binding the configuration library already derives, and a returned error the call site drops. Name the mechanism.
- One key, environment variable name or table entry spelled as a literal in several places, or the names of one table split across modules. Require one named constant or one accessor in the owning module.
- A boolean parameter that switches what a function does, or a result list that callers routinely discard parts of. Require passing in what differs and returning what callers use.

## Tests

### Test strength and portability

Evaluate what each added or edited test proves:

- Verify every acceptance criterion has a test that fails without the production change.
- Flag assertions that check subset inclusion where exact set equality is needed to catch over-grants or extra items.
- Flag tests that delete baseline happy-path coverage when adding race or edge-case tests.
- Flag end-to-end tests coupled to production-only bundle paths, build artefacts or timing sleeps that skip or fail against a local development server.
- Verify every fake, stub server or test double the diff adds or edits honours the real contract for each parameter the tests pass. A fake that filters items but reports the unfiltered total, ignores paging or skips validation lets broken callers pass.
- Flag test edits that weaken an assertion or mock out the unit under test to make broken behaviour pass.
