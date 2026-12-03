---
name: proof-of-work
description: "User-boundary proof paired with a design: lock proof cases before coding, run them on the built artifact, capture and inspect raw evidence, and audit claims before calling work done. Load when writing a design's done-when, planning verification, or before reporting built work finished."
tags: [design, planning, review]
---

# Proof of work

Unit and integration tests guard internal invariants and catch regressions. They often stay green while the built product fails on a user's first real step. Builders write tests from the same mental model as the code, mock the hard boundaries, and never cross the surface a user crosses.

This skill pairs with a design to close that gap. Before code exists, lock how every user promise will be proved at the real **boundary**. After tests pass, run those locked cases on the built artifact, capture and inspect raw **evidence**, and present a report a skeptical human can verify without reading code.

Automated tests are prerequisites. They never serve as user proof.

## Proof vs. stand-in

A proof crosses the real user boundary on the built artifact and delivers raw evidence from the final state. Anything shorter is a **stand-in**.

Every proof meets five rules:

1. **Locked before coding.** Define every proof case alongside the design, before implementation biases form.
2. **Real boundary.** Drive the built binary, live server, rendered app, installed package, or generated artifact from the user's real entry point. Mocks, internal function calls, and in-process test clients are stand-ins.
3. **Realistic data.** Exercise real-shaped inputs, existing state, and at least one failure path a user can trigger. Toy one-line fixtures hide real defects.
4. **Raw, inspected evidence.** Capture screenshots, verbatim commands and outputs, HTTP payloads, or read-back state. Open and inspect every captured artifact. A saved screenshot nobody looked at proves nothing.
5. **Fresh on the final edit.** Any edit after capture makes earlier evidence **stale**. Re-run proof after the final edit.

Open [references/surfaces.md](references/surfaces.md) for the concrete proof bar and stand-in traps of the surface your change touches: interactive UI (web, desktop, mobile), CLI or tool, HTTP or RPC service, library or generated artifact, data or batch job, or internal refactor. Use the repository's own stack or QA skills for driver mechanics.

## Phase 1: Proof Plan (at design time)

Write the **Proof plan** inside the design note, paired with its slices and `done-when` lines. Keeping it inside the design stops the proof from drifting away from the promises it tests.

Include proof cases for four sources:

- **Core user goals.** Every outcome the design's problem statement promises, from entry to observable result. When [[manual-first]] ran, its walkthroughs are the default proof cases. When [[behaviour-model]] ran, include its key user-visible journeys, refusals, and durability or concurrency invariants.
- **Failure and bad-input paths.** At least one realistic error, invalid input, or refusal a user can trigger, showing the clear message and clean recovery.
- **What must not move.** Every receiver listed in [[decompose]] section 5b: existing user flows, layout, or measured budgets (speed, memory, size) with before-and-after values on the same input.
- **Internal refactors.** Prove the user-facing flow above the refactored layer still works unchanged at the boundary, plus any promised budget move measured before and after.

Give each proof case five fields:

| Field | States |
| --- | --- |
| **Claim** | What the user can do or observe, in user words. |
| **Boundary** | Exact real surface and entry point the user touches. |
| **Setup and input** | Realistic starting state and data shape. |
| **Evidence** | Exact artifact that proves the claim and rules out silent errors (5xx, console errors, crashes, clipping, partial writes). |
| **Reachability** | `agent` if runnable in this environment, or `human-check` if an external constraint blocks it. |

### Declaring a Human check upfront

Check reachability before coding starts. If a claim needs physical hardware, a production secret, an unreachable external gateway, or human visual judgment on a specific device, mark it `human-check` at design time. Pair it with a short, exact runbook the person can run in two minutes: setup, exact action, expected observation, and cleanup.

Never mark a locally runnable path as `human-check`. Never discover an unreachable proof only at the end and silently drop it.

**Phase 1 is done when:** every user promise, slice `done-when`, failure path, and "what must not move" row has a locked proof case naming a real boundary, realistic input, raw evidence, and reachability.

## Phase 2: Execute, Inspect, Audit, Deliver (after tests pass)

### Cadence across slices

In a multi-slice design, close each slice's `done-when` by proving that slice's user-visible step at the real boundary. Catching broken wiring per slice stops integration debt from piling up. After the final edit across all slices, run the full locked Proof plan once on the finished whole so no later slice broke an earlier one or moved a receiver outside its bound.

### Execution rules

1. **Build and enter clean.** Rebuild or reinstall the artifact so stale builds cannot hide. Start from the user's real entry point, not a deep link or pre-warmed internal call.
2. **Capture raw evidence.** Save screenshots, verbatim terminal transcripts, response bodies, or persisted state read back after the action (and after a restart when durability is promised). Verify no silent errors accompanied the run.
3. **Inspect every artifact.** Open every screenshot, rendered file, or output log. State what is visibly present: text, values, layout, alignment, state transitions, and absence of errors.
4. **Failures fix the product, never the proof.** When a locked case fails, treat it as a product defect. Fix the code, add a regression test under [[testing-design]], and re-run the proof. If a locked case rested on a wrong design assumption, record the exact change and its reason in the Proof Report so the reviewer sees the deviation.
5. **Keep evidence fresh.** Any code or config edit invalidates prior evidence. Re-run every affected case and the final full pass after the last edit.

### Fresh-context audit

The builder who coded the feature shares its blind spots and rationalizes subtle defects in screenshots or logs. For visual, multi-step, or high-risk changes, start one fresh subagent with no shared conversation history to audit the captured evidence before handoff.

Give the auditor only three inputs:

- The design's problem statement (and manual walkthroughs, if any).
- The locked Proof plan.
- The raw captured evidence (artifact paths, screenshots, verbatim outputs).

Keep source code, unit test output, and builder reasoning out of the audit brief. Send this brief:

```text
You are auditing proof-of-work for a built change you did not write. Judge only from the
problem statement, the locked Proof plan, and the raw evidence below. Do not read source
code or trust narrative summaries.

<problem>
{design problem statement}
</problem>

<proof-plan>
{locked proof plan}
</proof-plan>

<evidence>
{verbatim outputs and paths to captured artifacts to inspect}
</evidence>

For each claim in the proof plan:
1. Check whether the evidence crossed the named real boundary with realistic input.
2. Inspect every linked artifact or output for the promised outcome and for silent errors.
3. Return one block per claim:

Claim <id>: PROVED | GAP
Observed: <concrete fact seen in the raw evidence>
Missing: none | <what is unproved, stale, mocked, or broken>
```

Every `GAP` blocks handoff. Fix the product or capture the missing real evidence, then run a new fresh-context auditor on the updated evidence. Do not argue an auditor's `GAP` away.

### The Proof Report

Present the **Proof Report** in your final handoff, mapped one-to-one to the locked Proof plan:

| Claim | User action (reproducible) | Raw evidence | Verdict |
| --- | --- | --- | --- |
| `<id>: <claim>` | `<exact command, request, or click path>` | `<inline output snippet or artifact path + inspection note>` | `PROVED` / `HUMAN CHECK` / `FAILED` |

Include:

- Any before-and-after numbers for "what must not move" rows.
- Any deviation from the locked Proof plan, with its reason.
- The fresh-context audit result when run (rounds and any gaps resolved).
- The exact runbook for any `HUMAN CHECK` item.

Keep throwaway proof artifacts out of tracked source unless the repository explicitly stores them. Promote repeatable regressions found during proof into proper automated tests under [[testing-design]].

**Phase 2 is done when:** every `agent` claim is `PROVED` by fresh, inspected evidence from after the final edit, every `GAP` from the fresh-context audit is closed, zero claims are `FAILED`, and every `human-check` claim carries its exact runbook.

## Smells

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
