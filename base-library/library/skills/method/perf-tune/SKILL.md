---
name: perf-tune
description: "Load when tuning a workload, build, or pipeline toward a numeric performance target across unattended iterations, or when an optimization session spends too long on uninformative benchmarks. Pairs an inference-first gate, a tiered referee script, fresh-context diff audits, and hourly strategy check-ins."
tags: [process, research]
---

# Performance Tuning Loop

Drive an existing workload toward a measured numeric target (latency, throughput, memory,
or output size) while keeping correctness and determinism invariants locked. Use
{{ skill_link("pursue-goal") }} instead when no working mechanism exists yet or when the
problem spans competing non-numeric dimensions.

This skill ships two bundled assets beside `SKILL.md`:

- **[references/goal-config.md](references/goal-config.md)** — `goal.toml` schema, neutral
  example, and the benchmark JSON stdout contract. Read it when setting up a new tuning
  session or writing the benchmark wrapper.
- **[scripts/perf_runner.py](scripts/perf_runner.py)** — stdlib-only referee CLI (`init`,
  `eval`, `record`, `checkin`, `status`) that enforces edit scope, runs verification before
  measurement, logs the out-of-band ledger, and renders hourly check-in reports. Run it
  directly from `<this skill's dir>/scripts/perf_runner.py`.

## 1. Interactive kickoff

1. Create a dedicated experiment branch or isolated worktree in the target repository;
   leave the default branch untouched.
2. Put all session state **outside git history** (a scratch directory or a gitignored
   state folder) so reverting failed edits never erases the ledger, profiles, or patches.
3. Write `STATE_DIR/goal.toml` per [references/goal-config.md](references/goal-config.md),
   locking tests, benchmarks, golden fixtures, and invariants under `forbid_edit`.
4. Run the baseline once:
   ```bash
   python3 <this skill's dir>/scripts/perf_runner.py init \
     --goal STATE_DIR/goal.toml --target TARGET_REPO --state-dir STATE_DIR
   ```
5. Read `STATE_DIR/current_profile.txt` and show the operator the baseline figure and top
   3–5 hotspots before starting unattended iterations.

Done when `STATE_DIR/state.json`, `STATE_DIR/baseline_profile.txt`, and
`STATE_DIR/current_profile.txt` exist and the operator sees the baseline and hotspot map.

## 2. Inference-first measurement gate

Before every `eval` call, pass four filters so the loop spends hours optimizing rather than
confirming obvious facts:

1. **Infer before executing.** When code reading, asymptotic complexity, call counts, or
   the current profile already settles the outcome, skip the benchmark. Every `eval` call
   requires `--why-measure` stating what inference alone cannot decide.
2. **Amdahl first.** Target hotspots that hold a meaningful share of remaining runtime
   (`>= min_hotspot_pct`). Standalone `--tier full` runs below that floor are refused by
   the referee unless batched (`--batch`).
3. **Batch safe mechanical wins.** Group 3–5 independent, obviously safe cleanups
   (eliminated allocations, hoisted invariant lookups, precomputed tables) into one
   measurement, and bisect only if the batch regresses or fails verification.
4. **Escalate tiers.** Screen ideas on `--tier fast` first. Promote to `--tier full` only
   after a clear fast-tier win, or when the fast tier cannot observe the hotspot.

## 3. Unattended iteration loop

Repeat until `goal_hit=true`, blocked on a quality or product trade-off, or stopped by the
operator:

1. Read `STATE_DIR/current_profile.txt` and recent `STATE_DIR/ledger.jsonl` lessons so you
   never repeat a dead end or chase an already-shrunk hotspot.
2. Pick the highest-leverage remaining hotspot and state a falsifiable hypothesis.
3. Implement one focused change (or coherent batch) strictly inside `allow_edit`. Preserve
   exact output semantics, including deterministic tie-breaking and iteration order when
   the contract requires bit-exact results.
4. Evaluate on the cheapest decisive tier:
   ```bash
   python3 <this skill's dir>/scripts/perf_runner.py eval \
     --state-dir STATE_DIR --tier fast \
     --hypothesis "..." --hotspot "<name>" --hotspot-pct <pct> \
     --why-measure "..."
   ```
   When verification fails or output drifts unexpectedly, use
   {{ skill_link("isolating-causes") }} to pinpoint the cause before retrying.
5. On a fast-tier win, confirm with `--tier full`.
6. **Fresh-context diff audit before keeping a full-tier win:** dispatch a read-only
   auditor over `git diff` alone (no prior coding transcript) to check correctness,
   boundary indices, determinism, invariant preservation, and maintainability. Fix every
   finding and re-verify before committing.
7. **Keep or revert:**
   - **Keep:** commit the change on the experiment branch following
     {{ skill_link("commit") }} with before/after numbers in the commit body, then run:
     ```bash
     python3 <this skill's dir>/scripts/perf_runner.py record \
       --state-dir STATE_DIR --verdict keep --lesson "..." --reprofile
     ```
     Pass `--reprofile` after every substantial win so the next iteration targets the
     *new* top bottleneck.
   - **Revert:** archive the diff and lesson first, then restore the working tree:
     ```bash
     python3 <this skill's dir>/scripts/perf_runner.py record \
       --state-dir STATE_DIR --verdict revert --lesson "..."
     git checkout -- .
     ```

Done on each iteration when the working tree is clean and `pending_eval` in
`STATE_DIR/state.json` is `null`.

## 4. Hourly check-in and strategy reset (non-blocking)

Whenever `eval` prints `checkin_due=true` (every `checkin_minutes`), or when a wall-clock
timer fires during a long run:

1. Render the progress window:
   ```bash
   python3 <this skill's dir>/scripts/perf_runner.py checkin --state-dir STATE_DIR
   ```
2. **Spawn a fresh-context Strategy Critic** (read-only subagent) handed **only**:
   - `STATE_DIR/goal.toml`
   - `STATE_DIR/STATUS.md`
   - `STATE_DIR/ledger.jsonl`
   - `STATE_DIR/current_profile.txt`
   Exclude the coding transcript from the past hour so the critic cannot inherit sunk-cost
   bias. Have it judge four questions:
   - **Measurement ROI:** did the window spend benchmark time on outcomes code reading
     could have settled?
   - **Hotspot alignment:** is the loop still attacking the #1 remaining bottleneck?
   - **Repeated failure families:** are multiple reverts failing for the same reason,
     signalling a dead family to abandon?
   - **Next-hour tactic:** pick one of `stay_course`, `pivot_hotspot`, `batch_small_wins`,
     or `escalate_tradeoff`.
3. Post a short progress update to the operator (metric delta from baseline, kept commits,
   measurement ROI, remaining top bottleneck, critic's next-hour tactic) and **continue
   immediately** without waiting for a reply. Pause only when `goal_hit=true` or when the
   next gain requires an operator-approved quality or behaviour trade-off.

## Completion criterion

A tuning session is done when:

- `STATE_DIR/state.json` records `pending_eval: null` and a kept full-tier reading that
  meets `target` (or the operator accepts the best achieved reading on a documented
  floor/trade-off).
- Every kept commit on the experiment branch passed the full `verify` command, a
  fresh-context diff audit, and `allow_edit`/`forbid_edit` scope checks.
- The experiment branch working tree is clean, the default branch is untouched, and
  `STATE_DIR/ledger.jsonl` plus `STATE_DIR/checkins/` hold the full audit trail.
