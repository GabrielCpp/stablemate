---
name: pursue-goal
description: "Unattended goal pursuit under a spend cap. Load when handed a goal directory, asked to iterate without the operator, or tending a live run."
argument-hint: "[the problem and the use cases, in the operator's words]"
tags: [process, research, review]
---

# Pursue a goal

An agent handed a goal picks one countable figure, pushes it to a bar, and stops while
other sides stay broken. This loop keeps the operator's whole goal in view. It owns the
goal, the ordered dimensions, the readings after each change, and what runs next. It
delegates individual execution skills with those dimensions in hand.

Work inside one directory per goal, the folder `ostler path notes <slug>` prints, outside
any tracked tree:

- `GOAL.md`: problem, use cases, means, mode, operator's words, decisions, dimensions, and
  active readings.
- `TRACKS.md`: open tracks, plus `## Bet` and `## Spent bets` in Improve mode.
- `TRIED.md`: one plain-words line per ended track, fix, or dead candidate, naming its
  result, why, and the gate or measure and cases that read it.
- `PROFILE.md`: Improve mode only. Holds record readings, ideal and actual path tables,
  waste counts, baseline spread, cause question and answer, and `Design fault:`.
- `BETS.md`: Improve mode only. Holds a compact one-line summary table of every ended bet
  and diagnosis (ground, measured result, failure mode, and refuted levers) plus full
  post-mortems for the latest 3–5 bets. Once `BETS.md` passes about 200 lines, move older
  full post-mortems to `ARCHIVE.md` while keeping the complete summary table live.
- `FRAMINGS.md` and `FIELD.md`: created on demand during mechanism search.
- `ARCHIVE.md`: older readings, spent-bet summaries, and archived full post-mortems moved
  out once `GOAL.md` or `TRACKS.md` passes about 150 lines or `BETS.md` passes about 200
  lines.

On resume, read `GOAL.md`, `TRACKS.md`, and `TRIED.md`, plus `PROFILE.md` and `BETS.md` in
Improve mode. Read `ARCHIVE.md` only when looking up a past reading.

## Two modes and references

Set one line in `GOAL.md`: `Mode: delivery` or `Mode: improve`. Omit it and the loop runs
as `Mode: improve`.

- **Delivery mode (`Mode: delivery`)** builds known capabilities end to end. Skip
  `PROFILE.md`, the cause question, and `## Bet`. Write the automated acceptance harness as
  the first track, then list dependency-ordered vertical slices under `## Open tracks`. Run
  independent slices in parallel via subagents when helpful. Switch a slice that fails to
  converge across two attempts into Improve mode until it clears.
- **Improve mode (`Mode: improve`)** repairs a failing system, searches for a mechanism
  when none exists, or removes waste beside a live process. Nothing paid runs before step 6.
  Work one track at a time so each change answers for its own result.

Load the reference that matches your current branch:

- [references/design-pivot.md](references/design-pivot.md): design-height diagnosis across
  `express`, `find`, `judge`, and `foresee`, spent grounds, forked bets, three-bet audits,
  and reviving `TRIED.md` lines.
- [references/mechanism-search.md](references/mechanism-search.md): choosing or replacing a
  mechanism from known practice, a field of three candidates, paper gates, an independent
  checker, a thinnest prototype, and ideal-path judgment.
- [references/deciding-test.md](references/deciding-test.md): before any test judges a bet,
  a prototype or a track, whether it can tell right from wrong and how many runs it needs.
- [references/waste-and-tending.md](references/waste-and-tending.md): ideal-path profiling,
  eight waste kinds, two-unit tax pricing, fresh-judge checks, cheapest-instrument ladder,
  kaizen versus kaikaku, and tending a live process or feed.
- [references/bottleneck-resolution.md](references/bottleneck-resolution.md): performance
  hotspot and issue failure-family share profiling, inference-first measurement gate,
  Amdahl/Pareto floor, tiered screening with paired deltas, safe mechanical batching,
  fresh-context diff audits, mandatory re-profiling, and periodic Strategy Critic
  check-ins. Delegate pure numeric tuning loops to {{ skill_link("perf-tune") }}.

## Steering

The `goal-steer` stop hook reads this folder in every session that loaded this skill, and
the clock hook reads `GOAL.md`. Keep these headings exact:

- `## Bet` in `TRACKS.md` (Improve mode only): keep **one** `## Bet` heading in the file —
  replace the active bet in place rather than appending a second `## Bet` heading, and
  archive closed bets under `## Spent bets`. Include `Tracks: <ended> of <allowed>`, and
  leave the body blank when no bet is active, never placeholder text like `None`. If
  duplicate `## Bet` headings exist, `goal-steer` reads the last one.
- `## Open tracks` in `TRACKS.md`: one bullet per unworked track, the next one first. An
  ended track leaves this list for `TRIED.md`.
- `## Spent bets` in `TRACKS.md` (Improve mode only): one dated line per ended bet pointing
  to its `BETS.md` entry and the reading that ended it.
- `## Decisions` in `GOAL.md`: non-blocking log of drafted use cases, means, dimensions,
  working assumptions, and parked forks. Writing here never releases the steering hook.
- `## Open question` in `GOAL.md`: strictly for hard blocks where no runnable work remains.
  Leave it blank when no hard block exists. A non-empty body lets the turn end. Move the
  operator's answer under step 1 and empty this section.
- `## Ready for review` in `GOAL.md`: omit or leave blank until every use case reads
  `works` with automated evidence on the built artifact, tests pass, and commits sit clean
  on the feature branch. A non-empty body with no unchecked `- [ ]` items lets the turn end.
- `## Met` in `GOAL.md`: the operator's words saying the goal is met. Only the operator's
  words go here.

The clock hook tracks spend across sessions and mirrors the ledger into `.clock.json`
beside `GOAL.md` (when writable) so spend carries across machines. It reads three more
items in `GOAL.md`:

- `Worth: <n> h` or `Worth: <n> min`: the spend the operator accepts. Only the operator
  raises it. On resume without the line, draft one under `## Decisions`.
- `## Figure`: one dated bullet per reading of the goal's primary figure, oldest first.
- `## Forecasts`: one dated bullet per checkpoint with the expected next reading and the
  result that ends the approach.

On Claude Code, the clock hook blocks one call at half worth and full worth, and refuses
calls outside the goal folder past twice worth. On Antigravity, the clock hook runs on
`PreInvocation` with non-blocking messages and capped idle gaps. Keep working past a time
nudge while open tracks remain and no hard block stops you.

Ending a bet never ends the turn while budget remains under `Worth:`. In Improve mode,
`goal-steer` issues a plateau warning — and releases the turn on the next flat stop — if
three newly ended bets or five doc-churn stops pass without moving `## Figure` or advancing
a track. Otherwise, a turn ends with work left only on running background work, a non-empty
`## Open question`, a non-empty `## Ready for review` with no unchecked items, or `## Met`.

## 1. The problem, use cases, and means

Copy the operator's problem statement into `GOAL.md` word for word, including any benchmark,
record, and figure they gave. Rewrite nothing.

Write numbered use cases under the problem, each naming a concrete situation and what
happens when it works. When the operator gave none, draft them in `GOAL.md`, log the draft
under `## Decisions`, and continue immediately. A later operator list replaces the draft.
Append later use cases with their dates.

Write **the means** under the use cases: what must produce the result for it to count, and
what must not. When omitted, draft it in `GOAL.md`, log it under `## Decisions`, and
continue immediately. A use case met by a forbidden means is unmet, however it scores.

Keep `## Operator's words` below the means. Copy every later remark about the goal or
approach verbatim with its date before acting on it. Under each remark that rules on the
approach, write `Check: <yes-or-no question every bet must pass>`. Only the operator retires
a check. Reread this section before every bet and on resume.

Set `Mode: delivery` or `Mode: improve` in `GOAL.md`, and log the reason under
`## Decisions`.

Done when `GOAL.md` holds the verbatim problem, numbered use cases, the means, `Mode:`,
`## Operator's words`, and any drafted items under `## Decisions`.

## 2. The dimensions

For every way the goal can fail, list who feels it, what they lose, whether money or time
buys it back, and with what. Order the list:

- Losses nothing buys back come first. Never trade them for lower rows.
- Losses money or time buys back come next, with that currency as a tradeable.
- A budget or deadline the operator gave is a **ceiling**. Cheaper or faster than today is
  a dimension that trades under the ceiling.

Also name the input dimension: what every stage reads and who produces it, including state
and checkpoints. Write the ordered list in `GOAL.md`, log the inferred order under
`## Decisions`, and continue immediately.

Done when `GOAL.md` holds at least two ordered dimensions naming who feels each and what
trades against it.

## 3. Read the record (Improve mode)

In Delivery mode, skip steps 3 to 5. Write the acceptance harness as the first track and
dependency-ordered vertical slices under `## Open tracks`, then jump to step 6.

In Improve mode, read recorded evidence before paying for any run: runs, transcripts,
benchmark results, diffs, and telemetry (`groom` for workhorse runs). Transcripts
come first because they show where the process stalled or was misled. Bills show only cost.
Scan oversized records with a script that counts losses per dimension and names visits to
read.

Record the primary figure's baseline and repeat or sample spread from existing runs. When a
stronger performer exists on the same inputs (an older version, human trace, oracle, or
baseline), compare its trace against the current trace where the gap first opens.

For a working mechanism or live process, run ideal-path versus actual-path profiling, count
all eight waste kinds, price recurring taxes, and run the fresh judge per
[references/waste-and-tending.md](references/waste-and-tending.md). An unrecorded stage is
the first tax. For performance bottlenecks or recurring issue/failure sets, also build the
ranked **share breakdown** in `PROFILE.md` (stage/component `%` of runtime or cost, or
failure-family/producer `%` of remaining failures) per
[references/bottleneck-resolution.md](references/bottleneck-resolution.md).

Done when `PROFILE.md` cites the record for every dimension, records baseline and spread
(or ideal/actual paths, waste table, and fresh-judge findings), holds the ranked
bottleneck or failure-family share table when applicable, and names the #1 remaining loss,
bottleneck, or tax in one line.

## 4. The cause question (Improve mode)

Write one plain-words question from the #1 remaining loss, bottleneck, or failure family:
why does this happen. Group recurring failures by shared producer before diagnosing single
cases so one fix clears the whole family. Hand the question to `isolating-causes` with the
record's failing and passing sets as cases, then `root-cause` for the why-chain. Test
hypotheses in `## Operator's words` first. Stop every why-chain at the producer or workflow
construct, never at a produced artifact or symptom.

Sort the cause by whether fixing it redraws the ideal path:

- **Execution cause:** existing stages stay and one stops wasting or failing. Fix it via
  kaizen or kaikaku in step 6.
- **Design cause:** the waste or failure is inherent to what the current design can do or
  how its stages are shaped.

When a loss shows on every case, a bet just ended, a ground is spent, or a design cause
shows, read [references/design-pivot.md](references/design-pivot.md) and ask the question
at design height (`express`, `find`, `judge`, `foresee` in `isolating-causes`). Stage bugs
never confirm a `Design fault:`.

Done when `PROFILE.md` holds the question, its answer, contrast cases for and against each
hypothesis, cause class, and `Design fault: <ability>: <limit>, shown by <loan and figure>`
or `suspected` when asked at design height.

## 5. The bet, then its tracks (Improve mode)

Read `BETS.md` and `## Operator's words` first. On Bet 1 of an existing system whose
`express` check passes on an exemplar and whose figure sits above its floor, the system in
place may be the bet. On every other bet (nothing built, figure at its floor, resumed
without a bet, or any bet after one ended), choose the mechanism through
[references/mechanism-search.md](references/mechanism-search.md), passing `BETS.md` so any
candidate keeping a spent ground or refuted lever stays out of `FIELD.md`. While
`Design fault:` reads `suspected`, open the diagnosis bet from
[references/design-pivot.md](references/design-pivot.md) first. A bet that replaces something
already built cites the run that removed the suspected cause and moved the result.

Write the bet under `## Bet` in `TRACKS.md` before opening tracks:

- **What it is.** The mechanism, its form, what it reads, and what its tracks leave alone.
- `Ground: <one sentence true of the mechanism as built at architecture or mechanism height that a change of design makes false; never a single guard, heuristic, or constant>`.
- `Changes: <which clause of the ended bet's Ground becomes false in code or data, and which confirmed Design fault ability it supplies>` (required after any ended bet).
- **The remarks it passes.** Every `Check:` in `## Operator's words` with this bet's answer
  and the part of the design that makes it true. One failed check drops the bet.
- **Its reach.** Why this mechanism meets the first use case when its tracks succeed, citing
  the prototype or exemplar check.
- **Its figures.** Ordered readings from today to the bar, each step larger than the spread
  in `PROFILE.md` (or read on a paired seam with smaller spread).
- **Its test.** What reads those figures, with the proof that it can decide (including the
  instrument ceiling and, when starting at the floor, a minimum-viable capability check
  before noisy or adversarial benchmarks) from
  [references/deciding-test.md](references/deciding-test.md).
- **Its end.** The reading that ends the bet, as a figure. Copy operator tripwires verbatim.
- `Repairs: 0 of <allowed>`. Set it before the first result, 1 by default. Every change made
  to the mechanism because of a result counts. Repairing a plain defect that kept the idea
  from being tested does not. A different mechanism is a new bet.
- `Tracks: 0 of <allowed>`. Set the allowed count before the first result.

Follow the fork rule in [references/design-pivot.md](references/design-pivot.md) whenever a
bet changes `## The means` or borrows a substitute product. After any ended bet, run a
fresh-context read-only checker against `GOAL.md`, `BETS.md`, and code to verify `Changes:`
falsifies the prior `Ground:` (and any spent ground), obeys `## The means`, and repeats no
refuted lever before Track 1 starts.

Hand the verified bet, question, profile, `BETS.md`, and dimensions to `brainstorm` for
single-cause ranked tracks under `## Open tracks`. Each track names its isolated
producer-seam check, any fast screen (preserving Dimension 1 symmetry and strata), and the
dimension it protects. Place cause-splitting checks ahead of fixes.

Done when `TRACKS.md` holds the verified bet under `## Bet`, `FIELD.md` holds the gated
survivor for any post-bet pivot, and single-cause ranked tracks sit under `## Open tracks`.

## 6. Work tracks

In **Delivery mode**, run the top open track (and independent slices sharing no files or
state via subagents). Integrate edits and verify each slice. If a slice fails to converge
across two attempts, pause it and run steps 3 to 5 on it in Improve mode.

In **Improve mode**, work one track at a time (or batch 3–5 independent, obviously safe
mechanical wins into one evaluation per
[references/bottleneck-resolution.md](references/bottleneck-resolution.md), bisecting only
on failure or regression). When a track is pure numeric tuning on a working mechanism with
locked invariants, delegate it to {{ skill_link("perf-tune") }}. Run the track's isolated
producer-seam check first; a dead track gets its `TRIED.md` line and the next track starts.
Gate new constructs with `vet-proposal` (and `decompose` when crossing modules or adding a
concept). Pass the inference-first gate and Amdahl/Pareto share floor (`>= 5%`) before any
expensive evaluation, lock verifiers/benchmarks/goldens against edits, verify invariants
before measuring, screen on a fast tier before full paired cases, and work through the
cheapest-instrument ladder in
[references/waste-and-tending.md](references/waste-and-tending.md) (freezing upstream inputs
and computing best-case kills before expensive runs). Before keeping a passing code win,
run a **fresh-context read-only diff audit** over `git diff` alone per
[references/bottleneck-resolution.md](references/bottleneck-resolution.md), and commit the
kept change (or record its exact base commit). When an experiment fails or regresses,
archive its patch under `<goal-dir>/patches/` and revert the working tree completely so
`git diff` is empty before the next track starts; never carry un-reverted trial edits
across tracks or bets. Label any symptom fix explicitly in `TRIED.md`
with why the producer is out of reach. For live processes, reload at the next boundary per
[references/waste-and-tending.md](references/waste-and-tending.md). Raise the bet's
`Tracks:` count by one for each track that ends.

Done when each finished track has a `TRIED.md` line naming the result, why, the measure or
instrument rung, and the cases it ran on, every kept code win cleared a fresh-context diff
audit, and Improve mode raised `Tracks:`.

## 7. Measure again

Run the operator's benchmark or automated acceptance harness (or read its last allowed run).
Judge every dimension with cited evidence, using paired per-case deltas whenever case
breakdowns exist so one regression cannot hide behind an average. A track clearing its own
check moves nothing until this reading says so. In Improve mode, check every other
dimension and waste kind for regressions, read the bet's figures beside their starting
values, and **re-profile** the bottleneck or failure-family share table in `PROFILE.md`
after every substantial win per
[references/bottleneck-resolution.md](references/bottleneck-resolution.md). Add a dated
bullet to `## Figure` in `GOAL.md`.

Write one line per use case: `works`, `works in part`, or `not yet`, with evidence and what
blocks any unmet one.

In Delivery mode, once every use case reads `works` with automated evidence on the built
artifact, tests pass, and commits sit clean on the feature branch, write
`## Ready for review` in `GOAL.md` with the evidence summary, branch name, and commit range.

Done when `GOAL.md` holds the reading, one line per use case and per dimension, and one line
saying where the goal stands.

## 8. Again and compact

Compact first when `GOAL.md` or `TRACKS.md` passes about 150 lines: move older readings and
spent bets to `ARCHIVE.md`. Keep the active goal, current bet or plan, and latest two
readings in live files. When `BETS.md` passes about 200 lines, move older full post-mortems
to `ARCHIVE.md` while keeping the one-line summary table of every ended bet and the latest
3–5 full post-mortems live in `BETS.md`.

In **Delivery mode**, return to step 6 for the next open track until every use case reads
`works`.

In **Improve mode**, run the non-blocking fresh-context **Strategy Critic** check-in per
[references/bottleneck-resolution.md](references/bottleneck-resolution.md) on every hourly
clock nudge, half-worth/full-worth checkpoint, or every 3–5 tracks inside a long bet to
audit measurement ROI, bottleneck/root-cause alignment, and repeated failure families, log
its tactic under `## Decisions`, and continue immediately. End the bet when its end reading
shows, its track or repair count is used up, or two consecutive `step-back` reviews name
the approach. Record a post-mortem entry
in `BETS.md` naming its `Ground:`, measured result, failure mode with its cause (or `cause
unknown`), whether the build matched the bet, and what survived or was refuted. Add a
one-line pointer under `## Spent bets` and empty `## Open tracks`. Follow
[references/design-pivot.md](references/design-pivot.md) for the three-bet audit, ground
changes, and reviving `TRIED.md` lines. While budget remains under `Worth:`, complete step 4
in the same turn. Then open the diagnosis bet while the cause is unconfirmed, or the next
non-fork bet through step 5 once it is confirmed. Log the pivot under `## Decisions` and
start Track 1 without waiting for operator approval.

For live feed tending, keep ticking and rebuilding the tax table per
[references/waste-and-tending.md](references/waste-and-tending.md) until the process
converges or stops.

The loop ends when `## Ready for review` is populated or when the operator fills `## Met`.

## Completion criterion

Checkable from the goal directory alone:

- `GOAL.md` holds verbatim problem, numbered use cases, means, `Mode:`, ordered dimensions,
  `## Operator's words`, `## Decisions`, `Worth:`, `## Figure`, `## Forecasts`, and readings
  per use case and per dimension.
- `## Open question` holds only a hard block with no runnable work left. `## Ready for
  review` appears only with automated evidence, passing tests, and clean commits. `## Met`
  holds only operator words.
- `GOAL.md` and `TRACKS.md` stay near or under 150 lines, and `BETS.md` stays compact near
  or under 200 lines (full summary table live, older full post-mortems in `ARCHIVE.md`).
- Improve mode: `PROFILE.md` cites records per dimension, baseline spread (or ideal/actual
  paths, waste table, and fresh judge), current ranked bottleneck or failure-family share
  table (refreshed after wins), cause question, contrast, why-chain, cause class,
  and `Design fault:` when asked at design height.
- Improve mode: `BETS.md` holds a one-line summary row per ended bet plus recent full
  post-mortems. `TRACKS.md` holds a single verified `## Bet` (`Ground:` at mechanism height,
  `Changes:` checked by a fresh reader after any ended bet, reach, spread-cleared figures,
  a test shown able to decide, end, `Repairs:`, and `Tracks:` matching `TRIED.md`),
  `## Spent bets`, and ranked single-cause `## Open tracks`. `FIELD.md` holds the gated
  survivor for post-bet pivots. Kept code wins passed a fresh-context diff audit, failed
  trials were archived under `<goal-dir>/patches/` and cleanly reverted, and long bets
  logged periodic Strategy Critic check-ins.
- `TRIED.md` logs every ended track, fix, or dead candidate with its gate or measure and
  cases. Spend stays within `Worth:` unless the operator raised it.
