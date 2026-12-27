---
name: drive-plan
description: "Drive a written plan to verified code with premise checks, red-to-green slices, and fresh-context review. Load when handed a plan file or an agent-written plan to implement."
tags: [process, review, testing]
---

# Drive a plan

An agent-written plan often holds stale paths, wrong premises, or missed callers. A builder that trusts the plan blindly and checks its own work ships bugs that the next agent reverts. This skill brings the multi-stage build, verify, fresh-review, and bounded-repair loop into one session.

Follow the steps in order. Never skip premise checks or fresh-context review to save turns.

## 1. Interrogate the plan against the live tree

Read the whole plan before editing any file. Check every concrete claim against the live tree:

- Confirm every named file, symbol, function signature, config key, and data shape exists as stated.
- Search callers and symmetric counterparts of every contract the plan changes.
- Search for existing owners of any helper, flag, validator, or concept the plan proposes to add.
- Check the git branch and uncommitted files so you do not sweep up someone else's work.
- Run the targeted baseline tests for the touched area on the untouched tree so the first red result proves something.

Sort every mismatch between the plan and the live tree into one of two buckets:

- **Mechanical drift.** A line shifted, a local name changed, or a file moved while the contract stayed the same. Record the adjustment and continue.
- **Premise fault.** The plan contradicts an approved page or invariant, duplicates an existing owner, misses a caller contract that would break, relies on a missing API, or leaves a behavior-changing ambiguity. Stop before editing any code. Report the exact contradiction with code citations and a recommended plan fix.

Done when every path, symbol, caller, and existing owner is checked against the live tree, the baseline status is recorded, and zero unresolved premise faults remain.

## 2. Lock slices, cases, and boundary proof

Convert the plan into a verifiable build contract before writing line one of code:

- **Slices.** Order the work into vertical slices where each slice leaves the tree runnable and verifiable. Keep the plan's order when it already satisfies this.
- **Cases.** Build the case list with [[hold-every-case]]. Write one line per rule, boundary, negative or bad-input case, and unchanged caller contract. Tie every case to its source in the plan, an approved page, or existing code.
- **Boundary proof.** Lock user-boundary proof cases with [[proof-of-work]] Phase 1 for every user-visible outcome.
- **Tradeoffs.** Write each simplifying assumption or deferred case in one line so the next reader sees what was left out and why.

Done when every plan requirement maps to at least one verifiable case, slices are ordered, and boundary proofs are locked.

## 3. Build one slice at a time, red to green

Work strictly one slice at a time in the locked order:

1. **See it red first.** Write the test for each case in the repo's real test setup, calling the real production entry point rather than mocking the unit under test. Run it and confirm it fails for the stated reason.
2. **Code once for the whole list.** Write the simplest code that holds every case so far. Reuse existing owners instead of adding synonyms or parallel branches. Apply [[root-cause]] before adding any catch, retry, sleep, fallback, waiver, or skipped test.
3. **Hold prior slices.** Run the new tests together with every earlier case. Never weaken, skip, or delete an existing test to make a change pass.
4. **Stay inside scope.** Fix defects inside the blast radius you touch. Log unrelated pre-existing defects separately instead of widening the diff.
5. **Checkpoint green slices.** When the session authorizes commits on a working branch, commit each finished slice by explicit path under [[commit]].

Done when every slice is built, every red case moved red to green, and all cases pass together.

## 4. Run fresh-context adversarial verification

A builder shares its own blind spots and rationalizes bugs in its own diff. Never certify your own implementation without an independent reading.

Open [references/fresh-review.md](references/fresh-review.md) before running this step. It holds the exact reviewer brief, the repair re-review brief, the fallback when subagents are unavailable, and the plan-fault versus code-bug decision table.

Dispatch one fresh subagent with zero shared conversation history and none of your builder rationale or doubts. Pass only:

- The original plan and any approved source pages it rests on.
- The exact diff range and commit list (`git diff <base>..HEAD` or working diff).
- The test command for the touched area.

The fresh reviewer runs two checks:

1. **Plan fidelity and blast-radius defects.** Confirm every plan requirement landed faithfully with no silent omissions, stubs, or unapproved behavioral changes. Run the applicable [[change-review]] readers across the one-hop blast radius (logic, boundaries, stored data, state lifecycles, structure and reuse, and test strength).
2. **Failing-test proof bar.** A finding blocks completion only when both conditions hold:
   - A concrete failing test run in the repo's real setup reproduces it on HEAD without weakening existing tests, or a fresh reader confirms an exact input-to-failure trace where no automated harness reaches the boundary.
   - The plan, an approved page, or a pre-existing caller contract asks for that behavior, and a real user or caller meets the loss.

Any finding that does not meet both conditions is debt. Record it in the handoff and leave the code alone.

Done when the fresh reviewer returns `CLEAN` or a verified list of blocking findings with failing tests or confirmed traces, plus optional debt.

## 5. Repair with fresh re-review and a circuit breaker

Fix every blocking finding from step 4 before closing:

1. **Keep reviewer tests intact.** Treat every failing test from review as immutable. Never weaken, skip, or delete it.
2. **Fix the origin for the whole list.** Follow [[hold-every-case]] and [[root-cause]]. Remove broken earlier repair branches before rewriting. Never stack special-case patches on a faulty structure.
3. **Re-run all cases.** Run every reviewer test and every previously green case together.
4. **Re-review every repair pass.** Repairs break what worked before. Send only the repair diff since the last review, plus the plan and case list, to a new fresh subagent using the repair brief in [references/fresh-review.md](references/fresh-review.md).
5. **Enforce the circuit breaker.** Stop after 3 repair rounds, or when the same defect area fails twice in a row. Load [[step-back]] and treat the stall as a plan or design fault. Do not push a fourth hacked pass. Report the exact fault, the failing tests, and whether to amend the plan or revert.

Done when all cases and reviewer tests pass and a fresh reading of the latest repair diff reports zero blocking findings.

## 6. Cut the diff, prove the boundary, and hand off

Run this closing pass once after the final edit. Any edit after this step invalidates the proof and requires re-running it.

1. **Cut the diff.** Read the full diff (`git diff <base>..HEAD` or working diff) top to bottom once. Delete every dead branch, unused helper, debug leftover, and edit no plan item or case requires.
2. **Prove the boundary.** Run the locked [[proof-of-work]] cases on the final built artifact. Run its fresh-context evidence audit for visual, multi-step, or high-risk changes.
3. **Run final checks.** Run every case test once on the final tree. Run the repo's declared check gate once when the session authorizes full checks. State explicitly any wider suite or check that did not run.
4. **Deliver a traceable handoff.** Report:
   - Each plan item beside its status and the exact test or proof artifact that closed it.
   - Review rounds run, blocking findings fixed, and any debt left untouched.
   - Any mechanical adjustments or tradeoffs recorded during the run.
   - The branch, commit range, and any remaining uncommitted paths.

Done when zero edits follow the final green run and boundary proof, zero blocking findings remain, and every plan item is accounted for in the handoff.
