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
the dimensions the goal has, the reading of what the process already recorded, and the
judgement after each change. Everything in between it hands to the skill that does that work,
with the dimensions in hand.

The loop works in a directory per goal, the folder `ostler path notes <slug>` prints,
outside any tracked tree: `GOAL.md` holds steps 1 and 2 and
every reading of step 7, `PROFILE.md` holds step 3, `TRACKS.md` holds the bet and the tracks
of steps 5 and 6, and
`TRIED.md` holds one plain-words line per track or fix that ended, with its result, why, and
what read the result: the measure and the cases it was read on.
A resumed goal starts by reading all four. Nothing paid runs before step 6: every reading
up to there comes from the record.

## Steering

The `goal-steer` stop hook reads this folder in every session that loaded this skill, and the
clock hook names `GOAL.md` as the purpose self-reflect tests. They read five headings, so keep
them exact:

- `## Bet` in `TRACKS.md`: the one approach in hand, as step 5 writes it, with a line
  `Tracks: <ended> of <allowed>`. The hook names no track while the bet is missing or its
  count is used up. It asks for the bet first.
- `## Open tracks` in `TRACKS.md`: one bullet per track not yet worked, the next one first.
  The hook holds the turn open on the top bullet. A track that ends leaves this list for
  `TRIED.md`.
- `## Spent bets` in `TRACKS.md`: each bet step 8 ended, with the reading that ended it.
- `## Open question` in `GOAL.md`: a choice only the operator can make, with its shapes, their
  cost and the recommendation. The hook lets the turn end while it has a body. When the
  operator answers, move the answer under step 1 and empty the section.
- `## Met` in `GOAL.md`: the operator's words saying the goal is met. Only the operator's
  words go there, and the hook then lets every turn end.

The clock hook also counts the work on the goal across sessions, and it reads three more
things in `GOAL.md`:

- A line `Worth: <n> h` or `Worth: <n> min`: the work the operator accepts for the goal. The
  operator sets it, and only the operator raises it. The hook blocks one call at half the worth
  and at the whole of it, and it refuses every call past twice the worth but an edit of the
  goal folder. A goal resumed without the line is given a drafted one, marked as the agent's.
- `## Figure`: one dated bullet per reading of the one figure the goal is judged by, oldest
  first. Step 7 adds a bullet. The hook shows the first and the latest beside the work spent.
- `## Forecasts`: one dated bullet per checkpoint, with the value the figure will read at the
  next checkpoint and the result that would end the approach. The hook shows the last one at
  the next checkpoint, beside the figure it forecast.

A turn ends with work left only on one of these: background work still running, an open
question, or the operator's met. Do not use any other stop judge in its place.

## 1. The problem and the use cases, in the operator's words

Copy the operator's problem statement into `GOAL.md` word for word, with the benchmark they
named, the record they pointed at, and every figure they gave. Rewrite nothing. A restated
problem is what the loop then pursues, and the restatement is the agent's, not the operator's.

Under it, copy the operator's use cases: numbered, each one a concrete situation they want to
work and what they expect to see when it does, in their words. The use cases are the
operator's acceptance of the goal, and the readings of step 7 are written against them. An
operator who gave a one-line goal and no use cases is asked for them once, with a drafted
list as the recommendation. Until they answer, the loop runs on the draft, marked as the
agent's, and the operator's list replaces it the moment it arrives. A use case the operator
adds later is appended with its date, and the next reading covers it.

Under the use cases, write **the means**: what must produce the result for it to count, and
what must not. A score says how much. The means says by whose work: "the product's own
planner makes every decision", "no reading past the fog", "no copy of the opponent". Draft it
when the operator gave none, ask once with the draft as the recommendation, and run on the
draft until they answer. A use case met by a forbidden means is not met, however it scores.

Under the means, keep `## Operator's words`: every later remark the operator makes about the
goal or the approach, word for word with its date, written before the next call acts on it.
Reread the whole section before a bet is written and when a session resumes. On a resumed
folder, gather the remarks already scattered through the files into it first.

Done when `GOAL.md` quotes the operator's problem, holds their numbered use cases, the means
and their later words in one section, and names the benchmark and the record.

## 2. The dimensions

A goal fails in more than one way, and each way is felt by someone. For every way the goal
can fail, write who feels it, what they lose, whether the loss can be bought back afterwards,
and with what. Then order the list:

- A loss nothing buys back comes first. It is never traded for anything below it.
- A loss that money or time buys back comes next, and the currency that buys it is thereby
  a tradeable, not an objective.
- A figure the operator gave, a budget or a deadline, is a **ceiling**. A quality the
  operator asked of a currency, cheaper or faster than today, is a dimension of its own,
  and it stays a tradeable: it is bought with spend under the ceiling, and it buys nothing
  above it.

Then look for the dimension nobody named: what the process reads to do its work. Ask what
every stage takes as its input and who produces that input, the process's own state and its
checkpoints included. The quality of that input sits under every loss above it, and it is a
dimension of its own.

The order is the agent's inference, and the operator's words stay as written in step 1.
Write the list to the operator once, in its order, with the order as the recommendation, and
continue on that order while they are away. Their answer, when it comes, reorders the list,
and the loop goes on from the reordered list. A list with one entry means the person was
lost; go back to who feels it before continuing.

Done when `GOAL.md` holds the ordered list, each entry with who feels it and what trades
against it, and the list has been sent to the operator.

## 3. Read the record

Before anything runs, read what the process already recorded: its runs, its transcripts, its
benchmark results and the diffs it delivered. For each dimension, write where its loss shows,
by stage and by producer, with the record cited: a diff, a report, a lap count, a transcript,
a bill. A transcript says where the process was misled or stalled, and a bill says only that
it cost, so the transcripts come first. A record too large to read is scanned by a script
that counts what each dimension shows and names the visits to read, and the reading cites
those visits.

Done when `PROFILE.md` names, for every dimension, where its loss shows and the record that
shows it, and the dominant loss is named in one line.

## 4. The cause question

From the dominant loss, write one question in plain words: why does this happen. Hand it to
isolating-causes with the record as its cases. Its answer is a cause, or a split between
producers that says which of them the loss comes from. A split is an answer: it decides
which fixes exist. When the approach in place is still the bet, a confirmation that needs a
new run is one of its tracks, and the answer stands as the split until that track runs.

Ask it at the right **height**. A loss that shows on every case, or that outlived three ended
bets, is a question about the design: what can this design not do, that the goal needs? A why
asked of one stage returns a fault in that stage, and the loop then repairs parts of a design
that cannot win. Name this height in the hand-over, so isolating-causes takes its design branch.
That answer is a `Design fault:` line, and it comes from runs on what exists today.

While that line reads `suspected`, the **diagnosis** is the bet. Write it under `## Bet` with
the fault as its sentence, today's figure and the figure each loan must reach, an end of one
verdict per ability, and its count. Its tracks are the runs that would settle the line, the
cheapest that can change the verdict first: a reading of records already paid for, then a
loan that a switch already gives, then a loan that needs code. It needs
no ground and no reach. Step 6 works its tracks. It ends on the confirmed line, it repairs
nothing, and it never counts among the ended bets on a ground. Write the cost of its runs
beside what is left of the worth. When they do not fit, the operator chooses under
`## Open question`.

A remark in `## Operator's words` that says why the process fails is a hypothesis from the
person who knows the field best. Test it first, as a cause, before any fix that claims to
answer it.

Done when `PROFILE.md` holds the question and its answer, each hypothesis with the cases
for and against it from the record, and the `Design fault:` line when the question was about
the design.

## 5. The bet, then its tracks

Every track repairs or extends some approach. That approach is the **bet**: what the loop
counts on to reach the use cases. A track that fails says little about the approach under it,
and a failure charged to the track alone leaves the approach standing for ever. So the bet is
written first, under `## Bet` in `TRACKS.md`, and every result is charged to it:

- **What it is.** List the tracks you would open. Then write what every one of them leaves as
  it stands: the mechanism, its form, what it reads. That is the bet. Its size is read off
  the tracks and is never chosen.
- **Its ground.** The ground is the design choice that the most ended bets left standing, as
  one sentence a change of design would make false: "one process answers every request",
  never a topic such as "the server". From the third ended bet on, copy it from the fresh
  reader's answer that step 8 keeps under `## Spent bets`, because the writer of a bet finds
  the ground that suits the idea in hand. With no such answer, run that review first. Write
  `Ground: <the sentence>`. When the reader names three ended bets on it, the ground is
  **spent**: the next bet makes the sentence false, and the line `Changes: <what replaces it>`
  says how, and names the `Design fault:` of `PROFILE.md` it removes. A count of ended bets
  says that a design is spent and never says why, so a replacement with no confirmed fault
  behind it is a guess: the diagnosis of step 4 is the bet until the fault is confirmed, and
  no replacement is recommended to the operator before then. A new name, weight, measure, part or fix that leaves the sentence true is the old
  bet again.
- **The remark it answers.** Quote the line of `## Operator's words` about the approach that
  this bet acts on. A remark no bet has answered goes ahead of the agent's own ideas.
- **Its reach.** The case, on paper, that this approach meets the first use case when every
  track under it succeeds in full. An approach whose best case leaves the use case unmet is
  no bet, however cheap its tracks are.
- **Its figures.** The readings that move between today and the bar, in the order this
  approach would move them, each with today's value and the value that says it moved. A
  benchmark stuck at its floor ranks nothing, so the first figure is one that moves today.
- **Its end.** The reading that ends the bet, as a figure. A tripwire the operator gave is
  copied here in their words.
- `Tracks: 0 of <allowed>`. Set the allowed count now, before the first result.

Where the bet comes from depends on reach. When the approach in place has a reach case that
holds on paper and a benchmark off its floor, it is the bet. In every other case the bet
comes from explore-then-improve, which holds the approach in place in its field as a control
beside candidates that differ in mechanism: a goal with nothing built, a benchmark at its
floor, a resumed folder whose `TRACKS.md` has no `## Bet`, and every bet after one ended. A
candidate that keeps what an ended bet kept is that ended bet, and it stays out of the field.
While a design fault is suspected, the diagnosis of step 4 comes before that search.

A bet that reaches the use cases by another means than step 1 names, or swaps the thing being
built for something borrowed, is a **fork**. A fork is never worked on the agent's own
decision, whatever standing rule says the agent decides alone, because it changes what the
product is. Write it under `## Open question` in `GOAL.md` with both shapes, their cost and a
recommendation, and take the best bet that is not a fork.

Then hand the bet, the question, the profile and the dimension list to brainstorm, and ask
for the tracks under the bet. Each track names the figure of the bet it moves, and its check
reads that figure, from the record where the record can. A track that needs a mark of its
own moves nothing the bet counts, so it leaves the list. A check that splits a cause between
producers goes ahead of any fix, because it decides which fixes are worth running. A bet that changes
the ground is judged by the benchmark or a figure of the bet, because a score that belongs to
the old ground favours the old ground. A reading
the operator alone can supply, such as what their own way of working costs, goes to the
operator and not into a track.

Done when `TRACKS.md` holds the bet under `## Bet` with its ground, reach, figures, end and count, and
the ranked tracks under `## Open tracks`, each with the figure it moves, its check and the
dimension it protects.

## 6. Work one track

Take the top track. Run its check. A track that dies gets its `TRIED.md` line and the next
track starts. A track that lives is worked by the skill that does its kind of work: a new
bet's first track is its thinnest whole, built as explore-then-improve hands it over, waste
in a mechanism that exists is self-improve, and a fix is judged by root-cause before it
lands. Each of them takes the
dimension list in place of a bar. Spend sits under the ceiling, and a spend above the
operator's standing authorization goes to the operator with the figure and a recommendation,
with the work that does not depend on the answer done.

One track is in hand at a time. A second one started before the first was read answers for
neither.

Every track that ends, dead or worked, raises the count on the bet's `Tracks:` line by one.

Done when the track's `TRIED.md` line is written, with the result, why, the figure of the bet
it read and the cases it was read on, and the bet's count is raised.

## 7. Measure again

Run the operator's benchmark, or read its last run when a fresh one is forbidden. A benchmark
with no task that reads the goal gets that task as the next track before any other. Judge
the goal across every dimension with the evidence cited: the diff and the report for what
was shipped, the lap count and the wall for how late, the transcripts for where the process
was misled, the bill for the ceiling. A count appears only where a dimension counts. A track
that cleared its own check has moved nothing until this reading says so. Read the bet's
figures in their order, each beside the value it was written with.

Then reread the use cases of step 1 and write one line per use case: works, works in part,
or not yet, each with the evidence that shows it and, for one not yet met, what stands in its
way. This is the progress the operator reads when they come back, so it is written for them
and in their vocabulary, and a use case nothing in the loop has touched says so instead of
being left out.

Done when `GOAL.md` holds the reading, one line per use case and one line per dimension, each
with its evidence, and one line saying where the goal stands.

## 8. Again

Rewrite the dimensions and the profile with what the reading taught. Then judge the bet. It
**ends** on the first of three: its end reading shows, its track count is used up, or a
step-back finding that names the approach itself stands across two reviews. Move an ended
bet under `## Spent bets` with the reading that ended it, and empty `## Open tracks`: a track
written under an ended bet does not pass to the next one. The next bet comes from step 5, or
an open question when only the operator can choose. A bet that stands keeps its count and its
end as written. Raising either is a new bet and goes through step 5.

When three bets have ended since the last review, and on a resumed folder with three or more
that no reader has judged, hand the ground to step-back before the next bet is written. The brief names
`## Operator's words` first and `## Spent bets` second, and carries no idea for the next bet.
It asks three things: which design choice the most ended bets left standing, with their names,
whether each `Changes:` line came true in what was built, and which remark about the approach
no bet has answered. A bet whose `Changes:` line did not come true stood on the old ground. Copy the answer under `## Spent bets`
with its date. The reader judges and stops there. One who goes on to choose or steer a bet has
become a worker, and the next review goes to a new reader.

Then reread `TRIED.md`.
A line is as dead as the measure that killed it. When the cause answer or the measure has
changed since a line was written, a line whose verdict rested on the old one returns to
`TRACKS.md` with a check on the new one. Return to step 4.
The loop ends when the operator says the goal is met, never when a track clears. Before a
session or a tranche ends, write where the goal stands in one line, so the next session
starts from the reading and not from the last track.

## Completion criterion

Each line checkable from the directory alone:

- `GOAL.md` names the means beside the use cases, and every forked bet sits under `## Open question`
  or under step 1 as the operator's answer.
- `GOAL.md` quotes the operator's problem and their numbered use cases, holds the ordered
  dimensions with who feels each, and holds a reading per loop with one line per use case and
  one per dimension.
- `PROFILE.md` cites the record for every dimension and holds the cause question with its
  answer. After three ended bets it holds a `Design fault:` line. While the line reads
  `suspected`, the bet in hand is the diagnosis. Once confirmed, the bet names the fault it
  removes.
- `TRACKS.md` holds one bet under `## Bet` with its ground, reach, figures, end and count, and
  lists every ended bet under `## Spent bets` with the reading that ended it. A diagnosis
  carries its loans' figures in place of ground and reach.
- `## Spent bets` holds a fresh reader's dated answer for every three ended bets, the bet's
  `Ground:` line copies the last one, and a spent ground has its `Changes:` line.
- `GOAL.md` holds every remark of the operator about the goal under `## Operator's words`,
  and the bet quotes the one it answers.
- `TRACKS.md` ranks every open track under `## Open tracks` by the dimension it protects, each
  with the figure of the bet it moves and its check.
- The count on the bet equals the `TRIED.md` lines written under it, and no track ran after
  the count was used up.
- `TRIED.md` has a line for every track or fix that ended, in words a reader outside the
  project follows, each naming the figure and the cases that read its result.
- No spend went above the ceiling, and every spend above the standing authorization carries
  the operator's answer.
