---
name: proof-of-work
description: "User-boundary proof paired with a design: lock proof cases before coding, run them on the built artifact, capture, inspect, and keep raw evidence artifacts, and audit claims before calling work done. Load when writing a design's done-when, planning verification, or before reporting built work finished."
tags: [design, planning, review]
---

# Proof of work

Unit and integration tests guard internal invariants and catch regressions. They often stay green while the built product fails on a user's first real step. Builders write tests from the same mental model as the code, mock the hard boundaries, and never cross the surface a user crosses.

This skill pairs with a design to close that gap. Before code exists, lock how every user promise will be proved at the real **boundary**. After tests pass, run those locked cases on the built artifact, save raw **evidence** files into a **proof bundle**, inspect every file, and hand back a report a skeptical human can judge directly from the saved artifacts without reading code.

Automated tests are prerequisites. They never serve as user proof.

## Proof vs. stand-in

A proof crosses the real user boundary on the built artifact and delivers raw evidence from the final state. Anything shorter is a **stand-in**.

Every proof meets five rules:

1. **Locked before coding.** Define every proof case alongside the design, before implementation biases form.
2. **Real boundary.** Drive the built binary, live server, rendered app, installed package, or generated artifact from the user's real entry point. Mocks, internal function calls, and in-process test clients are stand-ins.
3. **Realistic data.** Exercise real-shaped inputs, existing state, and at least one failure path a user can trigger. Toy one-line fixtures hide real defects.
4. **Raw, retained, inspected evidence.** Capture raw artifacts directly from the run into a surviving proof bundle: screenshots or video recordings for UI, full API call traces for services, full command-line traces for CLI or batch tools, and read-back state or logs. Open and inspect every artifact, and keep every file on disk through handoff so the human can verify each claim independently. A table row without a surviving artifact file is a stand-in.
5. **Fresh on the final edit.** Any edit after capture makes earlier evidence **stale**. Re-run proof after the final edit and replace or remove stale files so the bundle holds only final-state evidence.

Open [references/surfaces.md](references/surfaces.md) for the exact retained artifacts and stand-in traps required for each surface: interactive UI (web, desktop, mobile), CLI or tool, HTTP or RPC service, library or generated artifact, data or batch job, or internal refactor. Use the repository's own stack or QA skills for driver mechanics.

## Phase 1: Proof Plan (at design time)

Write the **Proof plan** with the slices it proves, in each slice's story, or in the plan of the work when no story exists. Each slice carries its `done-when` lines. Keeping the plan with the slices stops the proof from drifting away from the design.

Include proof cases for four sources:

- **Core user goals.** Every outcome the design's problem statement promises, from entry to observable result. When [[manual-first]] ran, its walkthroughs are the default proof cases. When [[behaviour-model]] ran, include its key user-visible journeys, refusals, and durability or concurrency invariants.
- **Failure and bad-input paths.** At least one realistic error, invalid input, or refusal a user can trigger, showing the clear message and clean recovery.
- **What must not move.** Every receiver listed in [[decompose]] section 6: existing user flows, layout, or measured budgets (speed, memory, size) with before-and-after values on the same input.
- **Internal refactors.** Prove the user-facing flow above the refactored layer still works unchanged at the boundary, plus any promised budget move measured before and after.

Give each proof case five fields:

| Field | States |
| --- | --- |
| **Claim** | What the user can do or observe, in user words. |
| **Boundary** | Exact real surface and entry point the user touches. |
| **Setup and input** | Realistic starting state and data shape. |
| **Evidence** | Exact retained artifact file(s) (screenshot/video, API trace, CLI trace, log dump) that prove the claim and rule out silent errors (5xx, console errors, crashes, clipping, partial writes). |
| **Reachability** | `agent` if runnable in this environment, or `human-check` if an external constraint blocks it. |

### Declaring a Human check upfront

Check reachability before coding starts. If a claim needs physical hardware, a production secret, an unreachable external gateway, or human visual judgment on a specific device, mark it `human-check` at design time. Pair it with a short, exact runbook the person can run in two minutes: setup, exact action, expected observation, and cleanup.

Never mark a locally runnable path as `human-check`. Never discover an unreachable proof only at the end and silently drop it.

**Phase 1 is done when:** every user promise, slice `done-when`, failure path, and "what must not move" row has a locked proof case naming a real boundary, realistic input, exact retained artifact files, and reachability.

## Phase 2: Execute, Inspect, Audit, Deliver (after tests pass)

### Cadence across slices

In a multi-slice design, close each slice's `done-when` by proving that slice's user-visible step at the real boundary. Catching broken wiring per slice stops integration debt from piling up. After the final edit across all slices, run the full locked Proof plan once on the finished whole so no later slice broke an earlier one or moved a receiver outside its bound.

### Proof bundle

Keep every raw artifact in one durable **proof bundle** directory so the reviewer can open and judge each claim directly.

- **Location.** Use the persistent artifact or proof directory provided by your harness, run, or repository when one exists. Otherwise create a dedicated proof directory outside tracked source (for example a gitignored directory or a persistent local folder outside the repo). Keep proof bundles out of tracked source unless the repository explicitly stores them, and preserve the bundle through handoff instead of writing to an ephemeral temp directory or deleting it during cleanup.
- **Direct raw capture.** Capture artifacts directly from the live run into files: screenshots and screen recordings for UI, full request/response traces and service logs for HTTP or RPC APIs, full terminal transcripts (command, stdout, stderr, exit code) for CLI or headless commands, and read-back file or state snapshots. Never reconstruct, summarize, or hand-edit raw traces from memory. Redact only secrets or credentials, marking each redaction explicitly.
- **Claim-linked naming and freshness.** Prefix each file with its claim id (for example `C1-entry.png`, `C1-flow.webm`, `C1-console.log`, `C2-api-trace.log`, `C3-cli-trace.log`). When code changes and you re-run a claim, overwrite or delete stale files so the bundle holds only evidence from after the final edit.

### Execution rules

1. **Build and enter clean.** Rebuild or reinstall the artifact so stale builds cannot hide. Start from the user's real entry point, not a deep link or pre-warmed internal call.
2. **Capture raw evidence to disk.** Save every required artifact for the touched surface directly into the proof bundle (such as screenshots or video, verbatim terminal traces, full HTTP or RPC call traces, accessibility check outputs, console and service logs, and persisted state read back after the action, and after a restart when durability is promised). Verify no silent errors accompanied the run.
3. **Inspect every artifact.** Open every screenshot, recording, trace, rendered file, or output log in the proof bundle. State what is visibly present: text, values, layout, alignment, state transitions, and absence of errors.
4. **Failures fix the product, never the proof.** When a locked case fails, treat it as a product defect. Fix the code, add a regression test under [[testing-design]], and re-run the proof. If a locked case rested on a wrong design assumption, record the exact change and its reason in the Proof Report so the reviewer sees the deviation.
5. **Keep evidence fresh and verify survival.** Any code or config edit invalidates prior evidence. Re-run every affected case and the final full pass after the last edit, remove stale artifacts from the bundle, and confirm every artifact path linked in the Proof Report exists on disk and is non-empty before handoff.

### Fresh-context audit

The builder who coded the feature shares its blind spots and rationalizes subtle defects in screenshots or logs. For visual, multi-step, or high-risk changes, start one fresh subagent with no shared conversation history to audit the captured evidence before handoff.

Give the auditor only three inputs:

- The design's problem statement (and manual walkthroughs, if any).
- The locked Proof plan.
- The raw captured evidence (the proof bundle directory path and every saved artifact file to inspect).

Keep source code, unit test output, and builder reasoning out of the audit brief. Send this brief:

```text
You are auditing proof-of-work for a built change you did not write. Judge only from the
problem statement, the locked Proof plan, and the saved raw artifact files below. Do not
read source code or trust narrative summaries.

<problem>
{design problem statement}
</problem>

<proof-plan>
{locked proof plan}
</proof-plan>

<evidence>
Proof bundle: {proof bundle directory path}
Artifacts: {list of saved artifact file paths per claim}
</evidence>

For each claim in the proof plan:
1. Verify at least one surviving, non-empty raw artifact file exists on disk for the claim.
   Flag GAP if a claim relies only on prose or an inline summary without a saved artifact.
2. Open and inspect every linked artifact to confirm it crossed the named real boundary
   with realistic input, delivered the promised outcome, and contains no silent errors.
3. Return one block per claim:

Claim <id>: PROVED | GAP
Observed: <concrete fact seen in the raw artifact file(s)>
Missing: none | <what is unproved, missing on disk, stale, mocked, or broken>
```

Every `GAP` blocks handoff. Fix the product or capture the missing real evidence, then run a new fresh-context auditor on the updated evidence. Do not argue an auditor's `GAP` away.

### The Proof Report

**The table is an index, not the proof.** Put the proof bundle directory path at the top of the **Proof Report** in your final handoff, and map rows one-to-one to the locked Proof plan:

```text
Proof bundle: <absolute or repo-relative path to surviving proof bundle directory>
```

| Claim | User action (reproducible) | Proof artifacts | Verdict |
| --- | --- | --- | --- |
| `<id>: <claim>` | `<exact command, request, or click path>` | `<link/path to every surviving artifact file + brief inspection note>` | `PROVED` / `HUMAN CHECK` / `FAILED` |

Every `PROVED` row links directly to at least one surviving, non-empty raw artifact file in the proof bundle. You may quote a short line from a trace for convenience, but an inline snippet or prose note never replaces the saved artifact file. A claim with no saved artifact on disk cannot be marked `PROVED`.

Include:

- Any before-and-after numbers for "what must not move" rows, linked to their raw measurement files.
- Any deviation from the locked Proof plan, with its reason.
- The fresh-context audit result when run (rounds and any gaps resolved).
- The exact runbook for any `HUMAN CHECK` item.

Promote repeatable regressions found during proof into proper automated tests under [[testing-design]].

**Phase 2 is done when:** every `agent` claim is `PROVED` by fresh, inspected, non-empty artifact files that survive in the proof bundle after the final edit, every `PROVED` row links directly to its saved files, every `GAP` from the fresh-context audit is closed, zero claims are `FAILED`, and every `human-check` claim carries its exact runbook.

## Smells

- Handing back a Proof Report table with prose notes or cherry-picked inline snippets and no retained artifact files to judge against.
- Deleting proof artifacts during cleanup or writing them to an ephemeral temp directory that vanishes before review.
- Hand-typing or reconstructing terminal or API output instead of capturing the raw trace directly from the run.
- Leaving stale artifacts from earlier iterations mixed into the final proof bundle.
- Pasting unit or integration test runner output as user proof.
- Mocking the database, network, renderer, or filesystem that owns the user risk.
- Entering a flow via an internal function or deep link past real wiring.
- Saving a screenshot or output file without opening and inspecting it.
- Reporting "it exited 0" or "it rendered" without verifying the user's goal and ruling out silent errors.
- Testing on one-line toy data instead of realistic inputs and existing state.
- Claiming done after editing code without re-running stale proof.
- Quietly weakening or deleting a locked proof case when it fails.
- Skipping the fresh-context audit on a visual or multi-step change.
- Discovering an environment blocker at handoff instead of declaring a `human-check` at design time.
