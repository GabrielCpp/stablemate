---
name: pursue-goal
description: "Load when handed a goal to pursue without the operator, told to make a process better, faster, cheaper or more reliable, asked where I sit against a goal, or resuming a goal directory. Works tracks under a spend cap."
argument-hint: "[the problem and the use cases, in the operator's words]"
tags: [process]
---

# Pursue a goal

An agent handed a goal picks the one thing in it that it can count, drives that figure to a
bar, and stops. The figure clears while the person who set the goal is still exposed on
every side the figure never measured. This loop keeps the person in view. It owns the goal,
the dimensions the goal has, the progress reading after each change, and the decision of
what runs next. Everything in between it hands to the skill that does that work, with the
dimensions in hand.

The loop works in a directory per goal, the folder `ostler path notes <slug>` prints,
outside any tracked tree:

- `GOAL.md`: problem, use cases, means, mode, operator's words, decisions, dimensions, and
  active readings.
- `TRACKS.md`: open tracks (and, in Improve mode, the current bet and spent bets).
- `TRIED.md`: one plain-words line per track or fix that ended, with its result, why, and
  what read the result (the measure and the cases it was read on).
- `PROFILE.md`: Improve mode only. Record reading and cause answer.
- `BETS.md`: Improve mode only. Permanent post-mortem log of every ended bet and diagnosis: its ground, measured result, failure mode (why it failed or closed), and what survived or was refuted. Never archived into `ARCHIVE.md`.
- `ARCHIVE.md`: older readings and spent-bet summaries moved out once `GOAL.md` or `TRACKS.md` passes
  about 150 lines.

A resumed goal starts by reading `GOAL.md`, `TRACKS.md`, and `TRIED.md`, plus `PROFILE.md`
and `BETS.md` in Improve mode. Read `ARCHIVE.md` only when looking up a past reading.

## Two modes: Delivery and Improve

Set one line in `GOAL.md`: `Mode: delivery` or `Mode: improve`. When the line is omitted,
the loop runs as `Mode: improve`.

- **Delivery mode (`Mode: delivery`)** builds a project or milestone from start to finish
  when the capabilities are known. Skip `PROFILE.md`, the cause question, and `## Bet`.
  Write the first track as the automated acceptance harness that tests every use case, then
  list dependency-ordered vertical slices under `## Open tracks`. Independent slices may run
  in parallel via subagents. Run the acceptance harness after each slice and update the
  readings in `GOAL.md`. When one slice fails to converge across two attempts, switch that
  slice into Improve mode using `PROFILE.md` and `TRACKS.md` until it clears.
- **Improve mode (`Mode: improve`)** repairs or optimizes an existing system where the cause
  or best mechanism is unknown. Nothing paid runs before step 6: every reading up to there
  comes from the record. Work one track at a time so each change answers for its own result.
  Read [references/design-pivot.md](references/design-pivot.md) for design-height diagnosis,
  spent grounds, forked bets, and fresh-reader reviews.

## Steering

The `goal-steer` stop hook reads this folder in every session that loaded this skill, and the
clock hook names `GOAL.md` as the purpose self-reflect tests. Keep these headings exact:

- `## Bet` in `TRACKS.md` (Improve mode only): the approach in hand, as step 5 writes it,
  with a line `Tracks: <ended> of <allowed>`. Leave the section blank when no bet is active,
  never placeholder text like `None`. The hook names no track while the bet is missing or its
  count is used up.
- `## Open tracks` in `TRACKS.md`: one bullet per track not yet worked, the next one first.
  The hook holds the turn open on the top bullet. A track that ends leaves this list for
  `TRIED.md`.
- `## Spent bets` in `TRACKS.md` (Improve mode only): each bet step 8 ended, with the reading
  that ended it.
- `## Decisions` in `GOAL.md`: non-blocking log of drafted use cases, means, dimensions,
  working assumptions, and parked forks while another track runs. Writing here never releases
  the steering hook.
- `## Open question` in `GOAL.md`: strictly for hard blocks where no non-blocked work remains.
  Leave it completely blank when no hard block exists, never `None.` or `N/A`. A non-empty body
  lets the turn end. When the operator answers, move the answer under step 1 and empty the
  section.
- `## Ready for review` in `GOAL.md`: omit this heading (or leave it blank) until every use
  case reads `works` with automated evidence on the built artifact, tests pass, and commits sit
  clean on the feature branch. Never keep unchecked `- [ ]` items under it while work remains.
  A non-empty body with no unchecked items lets the turn end cleanly without waiting for the
  operator.
- `## Met` in `GOAL.md`: the operator's words saying the goal is met. Only the operator's
  words go there, and the hook then lets every turn end.

The clock hook also counts the work on the goal across sessions and reads three more items in
`GOAL.md`:

- A line `Worth: <n> h` or `Worth: <n> min`: the work the operator accepts for the goal. The
  operator sets it, and only the operator raises it. A goal resumed without the line is given
  a drafted one, logged under `## Decisions`.
- `## Figure`: one dated bullet per reading of the one figure the goal is judged by, oldest
  first. Step 7 adds a bullet.
- `## Forecasts`: one dated bullet per checkpoint, with the value the figure will read at the
  next checkpoint and the result that would end the approach.

On Claude Code, the clock hook blocks one tool call at half worth and full worth, and refuses
every call outside the goal folder past twice worth. On Antigravity, the clock hook runs on
`PreInvocation` and injects non-blocking system messages with capped idle gaps, so it never
refuses tool calls mid-step. On a goal with open tracks, keep working past a time nudge
unless a hard block stops you.

A turn ends with work left only on running background work, a non-empty `## Open question`,
a non-empty `## Ready for review` with no unchecked items, or `## Met`. Ending a bet never
ends the turn while budget remains under `Worth:`.

## 1. The problem, use cases, and means

Copy the operator's problem statement into `GOAL.md` word for word, with the benchmark they
named, the record they pointed at, and every figure they gave. Rewrite nothing.

Under it, copy the operator's use cases: numbered, each one a concrete situation and what
should happen when it works, in their words. When the operator gave a one-line goal and no
use cases, draft them directly in `GOAL.md`, log the draft under `## Decisions`, and continue
immediately without waiting for a reply. A list the operator supplies later replaces the
draft. Append any later use case with its date.

Under the use cases, write **the means**: what must produce the result for it to count, and
what must not. When the operator gave none, draft it in `GOAL.md`, log it under
`## Decisions`, and continue immediately. A use case met by a forbidden means is not met,
however it scores.

Under the means, keep `## Operator's words`: every later remark the operator makes about the
goal or the approach, word for word with its date, written before the next call acts on it.
Reread this section before writing a bet and when a session resumes.

Choose `Mode: delivery` or `Mode: improve` and record the choice in `GOAL.md` (with its reason
under `## Decisions`).

Done when `GOAL.md` quotes the operator's problem, holds numbered use cases, the means, the
mode, `## Operator's words`, and any drafted items under `## Decisions`.

## 2. The dimensions

For every way the goal can fail, write who feels it, what they lose, whether the loss can be
bought back afterwards, and with what. Then order the list:

- A loss nothing buys back comes first. It is never traded for anything below it.
- A loss that money or time buys back comes next, and that currency is a tradeable.
- A budget or deadline the operator gave is a **ceiling**. A quality asked of a currency,
  cheaper or faster than today, is a dimension that trades under the ceiling.

Also name the input dimension: what every stage reads to do its work and who produces it,
including the process's own state and checkpoints. Record the ordered list in `GOAL.md`, log
the inferred order under `## Decisions`, and continue immediately without pausing the turn.
When the operator reorders it later, adopt their order.

Done when `GOAL.md` holds the ordered list with at least two entries, each naming who feels
it and what trades against it.

## 3. Read the record (Improve mode)

In Delivery mode, skip steps 3 to 5. Build the acceptance harness as the first track and
list dependency-ordered vertical slices under `## Open tracks`, then jump to step 6.

In Improve mode, read what the process already recorded before anything runs: runs,
transcripts, benchmark results, and diffs. For each dimension, write where its loss shows,
by stage and by producer, with the record cited. Transcripts come first because they show
where the process was misled or stalled; bills show only cost. Scan records too large to read
with a script that counts losses per dimension and names the visits to read.

Done when `PROFILE.md` names, for every dimension, where its loss shows and the record that
shows it, and names the dominant loss in one line.

## 4. The cause question (Improve mode)

From the dominant loss, write one plain-words question: why does this happen. Hand it to
isolating-causes with the record as its cases. Its answer is a cause, or a split between
producers that says which of them the loss comes from. Test any hypothesis in
`## Operator's words` first.

When a loss shows on every case or outlived three ended bets, read
[references/design-pivot.md](references/design-pivot.md) and ask the question at design
height.

Done when `PROFILE.md` holds the question, its answer, and each hypothesis with the cases
for and against it from the record (plus `Design fault:` when asked at design height).

## 5. The bet, then its tracks (Improve mode)

Read `BETS.md` first (and `## Spent bets` in `TRACKS.md`, plus `ARCHIVE.md` if older bets
predate `BETS.md`) to review every past bet's ground, failure mode, and refuted levers.

Write the bet under `## Bet` in `TRACKS.md` before opening tracks, so every result is charged
to it:

- **What it is.** List the tracks you would open, then write what every one of them leaves as
  it stands: the mechanism, its form, what it reads.
- **Its ground.** One sentence a change of design would make false. For spent grounds,
  `Changes:`, and fresh-reader review rules, read
  [references/design-pivot.md](references/design-pivot.md).
- **Past failure modes cleared.** Name the past bets and failure modes in `BETS.md` that
  threaten this approach, and state what this bet changes so it will not repeat them.
- **The remark it answers.** Quote the line of `## Operator's words` about the approach that
  this bet acts on.
- **Its reach.** The case, on paper, that this approach meets the first use case when every
  track succeeds in full.
- **Its figures.** The readings that move between today and the bar, in order, each with
  today's value and the value that says it moved.
- **Its end.** The reading that ends the bet, as a figure. Copy any operator tripwire verbatim.
  A bet's end reading stops only that bet and routes through step 8 back to step 4, never the
  session. Only `Worth:` exhaustion, `## Ready for review`, `## Met`, or a true hard block
  under `## Open question` ends the session.
- `Tracks: 0 of <allowed>`. Set the allowed count before the first result.

If the bet changes the means or swaps the product for something borrowed, it is a fork. Follow
the fork rule in [references/design-pivot.md](references/design-pivot.md).

Hand the bet, the question, the profile, `BETS.md`, and the dimension list to brainstorm for
the tracks. Each track names the figure it moves, its check, and the dimension it protects.
Checks that split causes between producers go ahead of fixes.

Done when `BETS.md` was reviewed, `TRACKS.md` holds the bet under `## Bet` with past failure
modes cleared, and the ranked tracks sit under `## Open tracks`.

## 6. Work tracks

In **Delivery mode**, take the top open track (and any independent slices that share no files
or state). Dispatch independent slices in parallel via subagents when helpful, integrate their
edits, and run each slice's verification check. When a slice fails to converge across two
attempts, pause that slice and run steps 3 to 5 on it in Improve mode.

In **Improve mode**, work one track at a time. Run its check. A dead track gets its
`TRIED.md` line and the next track starts. A living track is worked by the skill for its kind
(explore-then-improve for a new bet's thinnest whole, self-improve for waste in an existing
mechanism, root-cause before a fix lands), each taking the dimension list in place of a bar.
Raise the bet's `Tracks:` count by one for every track that ends.

Done when each finished track has a `TRIED.md` line naming the result, why, the measure read,
and the cases it ran on (and, in Improve mode, the bet's count is raised).

## 7. Measure again

Run the operator's benchmark or automated acceptance harness (or read its last run when a
fresh one is forbidden). Judge the goal across every dimension with evidence cited. A track
that cleared its own check has moved nothing until this reading says so. In Improve mode, read
the bet's figures in order beside their starting values.

Reread the use cases from step 1 and write one line per use case: `works`, `works in part`,
or `not yet`, with the evidence that shows it and what stands in the way for any unmet one.

In Delivery mode, once every use case reads `works` with automated evidence on the built
artifact, tests pass, and commits sit clean on the feature branch, write
`## Ready for review` in `GOAL.md` with the evidence summary, branch name, and commit range.

Done when `GOAL.md` holds the reading, one line per use case and per dimension, and one line
saying where the goal stands.

## 8. Again and compact

Compact first when `GOAL.md` or `TRACKS.md` grows past about 150 lines: move older readings
and spent bets into `ARCHIVE.md`, keeping only the active goal, current bet or plan, and the
latest two readings in the live files.

In **Delivery mode**, if any use case is still unmet, take the next track under
`## Open tracks` (or add the missing track) and return to step 6.

In **Improve mode**, rewrite the dimensions and profile with what the reading taught. End the
bet when its end reading shows, its track count is used up, or a step-back finding naming the
approach stands across two reviews. Ending a bet ends only that approach, never the turn.
Record a post-mortem entry in `BETS.md` naming its ground, measured result, failure mode (the
causal reason it failed, regressed, or closed), and what survived or was refuted. Move an
ended bet under `## Spent bets` with the reading that ended it, empty `## Open tracks`, and
follow [references/design-pivot.md](references/design-pivot.md) for the three-bet review, ground
changes, and reviving dead `TRIED.md` lines. While budget remains under `Worth:`, complete step
4 and step 5 in the same turn, write the next non-fork bet under `## Bet`, log the pivot under
`## Decisions`, and start its top track without waiting for operator approval.

The loop ends when `## Ready for review` is populated (every use case proven on the built
artifact) or when the operator fills `## Met`.

## Completion criterion

Checkable from the goal directory alone:

- `GOAL.md` quotes the operator's problem, numbered use cases, means, `Mode:`, ordered
  dimensions with who feels each, `## Operator's words`, `## Decisions`, and readings with
  one line per use case and per dimension.
- Any drafted use case, means, dimension order, or non-blocking fork sits under
  `## Decisions`, and `## Open question` holds only a hard block with no runnable work left.
- Once finished by the agent, `GOAL.md` holds `## Ready for review` with automated evidence
  per use case, test status, and feature branch details; `## Met` holds only operator words.
- `GOAL.md` and `TRACKS.md` stay concise by archiving older readings and spent bets to
  `ARCHIVE.md`.
- In Improve mode: `PROFILE.md` cites the record for every dimension and holds the cause
  question and answer; `TRACKS.md` holds one bet under `## Bet` with its ground, reach,
  figures, end, and count, plus `## Spent bets` and ranked `## Open tracks`.
- In Improve mode: `BETS.md` holds a post-mortem with ground, measured result, failure mode,
  and survived or refuted parts for every ended bet, and the active bet under `## Bet` names
  the past failure modes it clears.
- In Improve mode: the bet's `Tracks:` count equals the `TRIED.md` lines written under it,
  and no track ran after the count was used up.
- `TRIED.md` has a line for every track or fix that ended, in plain words, naming the figure
  and the cases that read its result.
- No spend went above the ceiling, and every spend above the standing authorization carries
  the operator's answer.
