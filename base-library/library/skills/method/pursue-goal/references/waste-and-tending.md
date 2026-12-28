# Waste profiling, instrument ladder, and live tending

Load this reference from [../SKILL.md](../SKILL.md) when profiling a working mechanism or
live process (step 3), running fixes cheaply (step 6), or tending a process from a feed
(step 8). Record every reading and cycle in `PROFILE.md`.

## Ideal path and eight waste kinds

Name the **unit of delivery** (a merged story, a written page, a benchmarked batch). Draw
the unit's **ideal path**: one box per stage, in order, each passed once with no retries,
hand steps, or dead time. Beside each stage, record actual visits, laps, turns, retries,
minutes, money, and output from the records.

A stage that left no record is the first tax. Add recording before tuning anything else.

Assign every minute and dollar in the gap to one of eight kinds. Record zero readings too:

| Kind | Signal in the record | Producer |
| --- | --- | --- |
| Rework lap | stage visited again on the same unit after a verdict | prior lap missed next stage's check |
| Repeat turn | turn repeating work an earlier turn already did | lost state, stale handoff, re-asking prompt |
| Retry | tool call fails then repeats, wraps, or ignores | defective instrument |
| Hand step | tail commit or operator finishes a stage's job | stage stopped early |
| Dead time | run paused on a gate, lock, quota, or person | stall with no route around it |
| Undone work | edit, file, or commit later reverted or deleted | acted before the check that rejects it |
| Open loop | output nobody reads, or defect filed nowhere | stage lacks a receiver |
| Oversize pass | single pass exceeds its ideal term | oversized input or unneeded work |

Break `Oversize pass` down by turn, test, call, or failure kind — and for compute, latency,
memory, or recurring failure-family shares, apply the ranked breakdown, inference-first
gate, tiered screening, and fresh-context diff audit in
[bottleneck-resolution.md](bottleneck-resolution.md). For timed runs, record
the script, its hash, and machine load at start and end.

For each gap item write its **reach**: what the unit costs if the item drops to zero. Ignore
items smaller than measurement resolution. For large items write the **roof**: the hardware
or task floor. An item near its roof needs less work, not faster tuning.

## Tax ranking and fresh judge

Set each unit's table beside previous units and count recurrence:

- **Two units make a tax.** Price each tax as `waste per unit * remaining units` in goal
  units (or minutes for an unframed live run). A recurring three-minute tax across thirty
  units outranks a one-hour one-off.
- **A one-off is a note** until it recurs or alone exceeds the unit's ideal path.
- **Previous runs are readings, never references.** Stable waste across units is the tax.

On every measure, hand the ideal path, actual path, kind table, and recurrence counts to a
fresh-context read-only judge (never a fork). Ask one question: **"Which waste here will the
next unit pay again, and what in the workflow produces it?"** Add its ranked items to
`PROFILE.md` without overruling them.

Queue the top unworked tax whose reach clears the floor and fits remaining budget. Work one
problem per kind at a time. Set its **cap** as `(reach / total gap) * remaining budget` in
money and hours. With zero money left, keep a cap in hours and read paid records only.

## Execution cause versus design cause

Sort every diagnosed tax by one test: would removing it redraw the ideal path?

- **Execution cause** keeps existing stages. Apply **kaizen** (small targeted fix) or
  **kaikaku** (stage rebuild when the tax dwarfs small fixes or three kaizen fixes fail to
  move the count). Run `step-back` before a fourth kaizen attempt on the same kind.
- **Design cause** drops, merges, or redraws stages. Redraw the ideal path and escalate to
  [design-pivot.md](design-pivot.md) and [mechanism-search.md](mechanism-search.md).

Fix where the why-chain stops (the producer or workflow construct). Label any retry, cap,
sleep, skip, fallback, smaller model, or artifact hand-repair as a **symptom fix** with why
the producer sits out of reach.

Avoid three fake parking slots:

- **Route: operator** applies only to what defines or accepts the unit, spends past the
  ceiling, or changes process output directly. Ask now with a recommendation.
- **Open loop** has the attendant as receiver. File the unowned defect now.
- **After the run** requires a boundary and a concrete reason the run must end first.

## Cheapest-instrument ladder

Before paying for a verification run, check paid records first. Freeze every upstream
input to the target stage once as a fixture, drop downstream work the reading ignores, and
pick the lowest rung that still resolves the variable:

| Rung | Runs | Reads |
| --- | --- | --- |
| a trace | nothing (existing record) | paper replay of the change |
| one turn | one prompt on frozen context | turn behavior and spend |
| one stage | target stage on frozen inputs | stage cost and output |
| whole system | all stages on a real unit | end-to-end goal figure |

Justify any rung costing over ten percent of remaining budget. Confirm end-to-end on the
whole system once at convergence, not on every small fix. Before an expensive run, compute
its best possible result from inputs alone. Kill runs whose best case misses the
prediction. Stop probes past twice their estimate.

Record one verdict at the first boundary that can show the change (next visit, next call,
or next gate):

- **Held:** target kind dropped by at least the floor and other kinds stayed flat or fell.
  If another kind rose, log that rise as the next tax.
- **Missed:** moved under the floor or reversed. Re-diagnose once with the new contrast. A
  second miss releases the problem.
- **Released:** cap spent or best-case killed. Record the reason and move on without
  chasing sunk cost.

## Live process and feed tending

When tending a live process, the attendant owns every workflow construct (prompt, node,
gate, tool, stage order) for the run's life without asking permission. The operator retains
three items: unit definition and acceptance, spending past the run's ceiling, and editing
output directly. Never edit live run state. Land fixes in the workflow source (for workhorse
runs, read via `groom`, commit, and trigger `reload` via `workhorse` at
the next boundary).

When a fix needs a resource the running process holds, compare tax price against lost run
minutes. Borrow at the next boundary when the tax wins. Complete non-blocking prep now when
the run wins.

For a **feed**, log one fixed-shape line on every ten-to-thirty-minute notification:

```
<stage> · lap <k>, stage median <m> · turn <elapsed> · doing: <phrase from transcript> · seen before: <lap or none> · working: <tax in hand, or converged>
```

Read `doing` from the live transcript, never the node name. Read `seen before` against
earlier laps of this unit. Start a full measure immediately when lap count exceeds the
stage median or `seen before` names a lap. For a **paid run** with no feed, run the
cheapest instrument rung yourself and cite any paid record that answers the question.

Write a one-screen report at every measure:

1. Top tax in one sentence (kind, units hit, price per unit, open cycle).
2. Up to five ranked kinds with evidence, construct, cause class, and cycle state.
3. Grades for changes whose boundary passed (target and all other kinds before and after).
4. Null report: one line per kind naming the stages checked and what they read.
5. Verdict word: `improving` (last change held), `taxed` (unowned recurring kind),
   `converged` (no kind recurs on two units and every one-off sits below ideal path), or
   `unrecorded` (stage left no record). Add wall time and bill against human effort at run
   end.

The queue empties when the process reports `converged`. Keep reading live ticks, and open a
new cycle on the first kind that appears twice.
