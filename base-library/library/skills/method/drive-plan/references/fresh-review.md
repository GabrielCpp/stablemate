# Fresh-context review and repair briefs

Load this reference during steps 4 and 5 of [SKILL.md](../SKILL.md). It supplies the exact subagent briefs, the fallback when subagents are unavailable, and the rule for sorting plan faults from code bugs.

## First-pass fresh reviewer brief

Start a fresh subagent with zero conversation history. Give it none of the builder's explanations, assumptions, or doubts. Send this brief verbatim with the placeholders filled:

```text
You are reviewing an implementation of a written plan that you did not build. Judge only
from the plan, the approved sources it names, the diff, and the live codebase. Ignore any
claim that the code works unless you verify it directly.

<plan>
{full plan text or absolute file path}
</plan>

<diff>
Base: {base ref or "working tree"}
Diff command: {exact git diff command}
Commits: {commit list or "uncommitted"}
</diff>

<tests>
Test command(s): {exact command(s) for touched area}
</tests>

Run these checks in order:
1. Plan fidelity. Walk every item and acceptance rule in the plan. Confirm each landed in
   production code with no stubs, silent omissions, or unapproved behavior changes.
2. Blast-radius defect hunt. Load change-review and check the diff plus one hop outward:
   direct callers, symmetric counterparts, extracted files, and enum or switch tables.
   Check logic on concrete values, trust boundaries, stored data round-trips, async and
   state lifecycles, reuse or duplicate concepts, and test honesty (tests must call real
   code, assert exact outcomes, and fail without the production change).
3. Prove every blocking candidate. A finding is BLOCKING only when both hold:
   a) Proof: write or run a failing test in the repo's real test setup that fails on HEAD
      for the stated reason without weakening existing tests. If no test harness reaches
      that boundary, give a verified trace from real input to wrong outcome and confirm
      no existing guard or caller prevents it.
   b) Standing: the plan, an approved page, or a pre-existing caller contract asks for
      what the check tests, and a real user or caller meets the loss.
   Everything else (rare edge cases nobody asked for, style preferences, optional cleanup)
   goes under DEBT, never BLOCKING.

Do not edit production code. If you write failing tests, leave them failing on disk (or
provide exact test code) and report their failure output.

Return exactly:
- Verdict: CLEAN | BLOCKED | PLAN_FAULT
- Plan coverage: one line per plan item (LANDED | MISSING | DIVERGED)
- Blocking findings: for each, path:line, input or trigger, broken requirement, and failing
  test path with failure output (or confirmed trace)
- Debt: optional non-blocking findings, one line each
```

## Repair-diff fresh re-review brief

After every repair pass in step 5, start a new fresh subagent with zero conversation history. Give it only the delta since the last review plus the plan and case list:

```text
You are auditing a repair diff written to fix review findings on a plan implementation.
You did not write the code or the repair.

<plan>
{full plan text or absolute file path}
</plan>

<addressed-findings>
{list of blocking findings and failing test paths from the prior review}
</addressed-findings>

<repair-diff>
Diff command: {exact git diff command covering only the repair pass}
</repair-diff>

<tests>
Test command(s): {exact command(s) covering all cases and reviewer tests}
</tests>

Check:
1. Every reviewer test still exists intact, was not weakened or skipped, and now passes.
2. The repair fixed the origin cleanly rather than stacking a special-case patch or adding
   an unapproved escape hatch.
3. The repair diff introduced no new defect in the touched code, callers, or earlier slices.
   Prove any new blocking finding with a failing test or confirmed trace under the same
   two-part bar.

Return exactly:
- Verdict: CLEAN | BLOCKED | PLAN_FAULT
- Test integrity: INTACT | WEAKENED (cite exact diff line if weakened)
- New blocking findings: none, or path:line with failing test or confirmed trace
- Debt: optional non-blocking findings, one line each
```

## Fallback when subagents are unavailable

Some single-agent environments cannot spawn subagents. When no subagent tool exists, simulate the context boundary mechanically:

1. Re-read the original plan from disk rather than from memory.
2. Run `git diff <base>..HEAD` (or `git diff`) and read every changed hunk as a hostile reviewer who expects to revert the change.
3. For each changed function, trace concrete ordinary, boundary, empty, and error inputs by hand from the diff.
4. Search the repo for every direct caller and every sibling implementation of symbols changed or added in the diff.
5. Write at least one adversarial test you did not write during building (for example a negative input, boundary value, or caller integration) and run the full test set.
6. Record in the handoff that fresh-context subagent review was unavailable and that cold-read self-audit ran instead.

## Sorting a plan fault from a code bug

Do not try to code past a broken plan. Use this table in steps 1, 4, and 5:

| Signal | Classification | Action |
| --- | --- | --- |
| Implementation missed a plan step or has a logic error | Code bug | Fix in step 5 and re-review |
| A test fails because a caller breaks when the plan is followed literally | Plan fault | Stop, cite the caller and contradiction, propose a plan amendment |
| Two plan steps or a plan step and an approved spec contradict each other | Plan fault | Stop, quote both sources, ask the owner which holds |
| The plan proposes a new abstraction that duplicates an existing owner in the tree | Plan fault | Stop before coding (or pause repair), show the existing owner, propose reusing it |
| Three repair rounds still leave blocking findings in the same area | Design or plan fault | Trip the circuit breaker, run `step-back`, report exact fault and revert or amend options |
