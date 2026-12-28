# Performance and issue root-cause bottleneck resolution

Load this reference from [../SKILL.md](../SKILL.md) in Improve mode whenever optimizing a
performance figure (latency, throughput, memory, build time, or output size) or driving
down a recurring defect or failure rate (steps 3, 4, 6, 7, and 8). When a goal or a
self-contained track is pure numeric optimization on a working mechanism with locked
invariants, delegate the tuning loop directly to {{ skill_link("perf-tune") }} and its
referee script.

## 1. Decompose the remaining gap by share (`PROFILE.md`)

Never tune or patch from a single aggregate score. Before opening tracks, break the
remaining gap into a ranked table in `PROFILE.md` whose rows account for ~100% of
remaining cost or remaining failures:

- **Performance bottlenecks:** rank stages, modules, and functions by wall time, memory,
  allocations, or I/O (`cost`, `% of remaining total`, call count, complexity, and
  hardware or algorithmic roof).
- **Issue root-cause bottlenecks:** group failing cases, errors, or rework laps by
  **failure family** and **suspected producer** (`failed cases`, `% of remaining failures`,
  passing-case contrast, and whether one producer fix clears the whole family).

**Re-profile after every substantial win.** Whenever a kept change cuts the primary figure
meaningfully or resolves a failure family, re-run the profiler or failure-family tally and
refresh the ranked table in `PROFILE.md` *before* choosing the next track. Yesterday's #2
bottleneck is now #1; optimizing an already-shrunk share wastes turns.

## 2. Group and confirm root causes before fixing

Before editing code on an issue bottleneck, separate **producer causes** from **case
symptoms**:

1. Hand the full failing and passing sets to {{ skill_link("isolating-causes") }} to rank
   candidate producers by **contrast** (what explains the failure family without breaking
   passing cases), then trace the why-chain with {{ skill_link("root-cause") }} until it
   stops at the producing construct.
2. Prefer one producer fix that collapses an entire failure family over case-by-case
   patches. Label any unavoidable workaround as a symptom fix in `TRIED.md` with why the
   producer sits out of reach.
3. Watch for **masked bottlenecks**: when removing cause A exposes a new failure mode or
   shifts cost into stage B, record that finding in `PROFILE.md` and re-rank before
   reverting or stacking changes.

## 3. Inference-first measurement gate and Amdahl/Pareto floor

Every expensive benchmark or full evaluation run must pass four filters so the loop spends
its budget solving bottlenecks rather than confirming obvious facts:

1. **Infer before executing.** When code reading, asymptotic complexity, call counts,
   static analysis, or the current `PROFILE.md` already settles whether a change helps or
   fails, skip the benchmark. State in one line *what inference alone cannot decide* before
   running an expensive evaluation.
2. **Amdahl / Pareto share floor (`>= 5%`).** Target bottlenecks holding at least ~5% of
   remaining runtime or remaining failures. Refuse standalone authoritative runs on smaller
   shares unless batching.
3. **Batch safe mechanical wins.** Group 3–5 independent, obviously safe mechanical
   cleanups (hoisted invariant lookups, eliminated redundant copies or allocations,
   precomputed tables) into one authoritative verification and measurement, and bisect only
   if the batch fails verification or regresses. Keep uncertain algorithmic changes and
   root-cause isolation one variable at a time.
4. **Lock verifiers and screen in tiers.** Keep tests, benchmarks, golden fixtures, and
   invariants untouched (or under `forbid_edit`). Run invariant verification *before*
   measuring performance. Screen ideas on a fast representative subset first; promote to
   the full authoritative suite only on a clear fast-tier win (or when the fast tier cannot
   observe the bottleneck). Judge full-tier runs on **paired per-case deltas** (`median`,
   `min`, `max`, `wins`, `losses`) so a regression on one workload or case cannot hide
   behind an average, and update both fast and full baselines together on keep.

## 4. Fresh-context diff audit before keeping

Before committing any kept optimization or root-cause fix that passed full verification:

1. Dispatch a **fresh-context read-only auditor** handed **only** `git diff`, the stated
   invariants or acceptance contract, and the changed files (never the prior coding
   transcript).
2. Have it verify four things:
   - **Semantic and determinism fidelity:** exact output semantics, tie-breaking, iteration
     order, numerical stability, and cache invalidation.
   - **Boundaries and error paths:** off-by-one indices, empty/degenerate inputs, timeouts,
     and cleanup paths.
   - **Producer vs. symptom:** the change fixes the confirmed producer rather than masking
     a symptom or weakening a check.
   - **Maintainability:** no dead code, leftover probes, or unrelated edits.
3. Fix every valid finding and re-verify before committing. When reverting a failed
   attempt, archive `git diff` under `<goal-dir>/patches/` and log the lesson in `TRIED.md`
   before restoring the working tree so dead ends remain inspectable out of band.

## 5. Periodic fresh-context Strategy Critic check-in (non-blocking)

On every hourly clock nudge, half-worth or full-worth checkpoint, or every 3–5 tracks
within an active bet:

1. Summarize the window in `PROFILE.md` or `GOAL.md`: primary figure delta from baseline
   and from the last check-in, kept vs. reverted tracks, **measurement efficiency and ROI**
   (time or spend on kept evaluations divided by total evaluation time or spend), and the
   refreshed top 3 remaining bottlenecks or failure families.
2. Spawn a **fresh-context read-only Strategy Critic** handed **only** `GOAL.md`,
   `PROFILE.md`, `TRACKS.md`, `TRIED.md`, and `BETS.md` — exclude the coding transcript so
   the critic carries no sunk-cost bias. Ask it four questions:
   - **Measurement ROI:** did the window spend evaluation time or budget on outcomes code
     reading or a cheaper instrument rung could have settled?
   - **Bottleneck alignment:** is the loop still attacking the #1 remaining share of time
     or failures, or drifting into low-share tweaks and case-by-case symptom patches?
   - **Repeated failure families:** are multiple reverts or dead tracks failing for the
     same underlying reason, signalling a dead approach family or an unconfirmed
     `Design fault:`?
   - **Next-window tactic:** choose one of `stay_course`, `pivot_bottleneck`,
     `batch_small_wins`, `escalate_design_fault`, or `escalate_tradeoff`.
3. Log the critic's verdict under `## Decisions`, post a short progress update in
   interactive sessions, and **continue immediately** while budget remains. Pause under
   `## Open question` only on a genuine hard block or operator-approved trade-off.
