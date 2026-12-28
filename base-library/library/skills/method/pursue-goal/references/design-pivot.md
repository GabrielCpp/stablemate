# Design-level diagnosis and pivot rules

Load this reference when running Improve mode (`Mode: improve`) and any of these apply:
a loss shows on every case, three bets have ended, a bet changes the means or swaps the
product for something borrowed, or the cause or measure changed since earlier entries in
`TRIED.md`.

## Design-height cause question

Ask the cause question at the right **height**. A loss that shows on every case, or that
outlived three ended bets, is a question about the design: what can this design not do, that
the goal needs? A why asked of one stage returns a fault in that stage, and the loop then
repairs parts of a design that cannot win. Name this height in the hand-over, so
isolating-causes takes its design branch (`express`, `find`, `judge`, `foresee` in
`isolating-causes/references/design-faults.md`). Push an exemplar through `express` first.
Time-slice handovers only locate decisions and keep `Design fault:` at `suspected`. Only an
`express` failure proof or an ability stand-in loan sets `Design fault:` to `confirmed`. A
loan confirms only when supplying the missing ability moves the goal's own result past its spread
in a test that can decide ([deciding-test.md](deciding-test.md)). The line cites that run. Once
a ground is spent or fails `express`, no bet or track may repair stage bugs on that ground.
Diagnosis serves only to confirm which ability replacement candidates in
[mechanism-search.md](mechanism-search.md) must supply.

While that line reads `suspected`, the **diagnosis** is the bet. Write it under `## Bet` with
the fault as its sentence, today's figure and the figure each loan must reach, an end of one
verdict per ability, and its count. Its tracks are the runs that would settle the line, the
cheapest that can change the verdict first: a reading of records already paid for, then a
loan that a switch already gives, then a loan that needs code. It needs no ground and no
reach. Step 6 works its tracks. It ends on the confirmed line, it repairs nothing, and it
never counts among the ended bets on a ground. Write the cost of its runs beside what is left
of the worth. While budget remains under `Worth:`, open the diagnosis bet in the same turn,
log the pivot under `## Decisions`, and start its top track without waiting for operator
approval. Pause under `## Open question` only when every remaining candidate is a fork or
when the cheapest diagnosis exceeds the remaining `Worth:` budget.

## Ground and spent grounds

Every bet in Improve mode records its ground:

- **Its ground (mechanism height).** The ground is the architectural or mechanism-level
  design choice that the most ended bets left standing — a structural commitment about
  representation, control loop, state model, or interface that multiple tracks work inside,
  stated as one sentence a change of design would make false: *"one stateless rule table
  scores each step independently without lookahead"* or *"one process answers every
  request"*, never a topic such as *"the server"*. Never write a single `if`-statement,
  guard clause, local heuristic rule, threshold, or numeric constant as a `Ground:`;
  tweaking a guard or parameter inside the same mechanism belongs to `Repairs:` or
  `perf-tune`, not a new bet. From the third ended bet on, copy `Ground:` from the fresh
  reader's answer kept under `## Spent bets`, because the writer of a bet finds the ground
  that suits the idea in hand. With no such answer, run that review first. Write
  `Ground: <the sentence>`.
- **Spent ground.** A ground is **spent** when either two consecutive `step-back` reviews name
  the approach or three ended bets share that design choice, whichever happens first. Then the
  next bet makes the sentence false, and the line `Changes: <what replaces it>` says how and
  names the `Design fault:` ability of `PROFILE.md` it supplies. A count of ended bets says
  that a design is spent and never says why, so a replacement with no confirmed fault behind it
  is a guess: the diagnosis above is the bet until the fault is confirmed, and no replacement
  is recommended to the operator before then. When a ground is spent and budget remains under
  `Worth:`, open either the diagnosis bet (while `Design fault:` reads `suspected`) or the
  next non-fork replacement bet from [mechanism-search.md](mechanism-search.md) in the same
  turn, log the pivot
  under `## Decisions`, and start its top track without waiting for operator approval. Pause
  under `## Open question` only when every remaining candidate is a fork or when the cheapest
  diagnosis exceeds the remaining `Worth:` budget. A new name, weight, measure, part or fix
  that leaves the sentence true is the old bet again.

The current design in place is the bet only on Bet 1 when an exemplar passes its `express`
check and its benchmark sits off the floor. Every bet after an ended bet (and any bet from
nothing built, at the floor, or resumed with an empty `## Bet`) comes from
[mechanism-search.md](mechanism-search.md), holding the current design as control in
`FIELD.md` beside candidates that differ in mechanism. Pass `BETS.md` to mechanism search:
any candidate that keeps a
spent ground or repeats a recorded failure mode or refuted lever stays out of the field. While
`Design fault:` reads `suspected`, the diagnosis bet runs before that search.

Before Track 1 of any post-bet pivot, a fresh-context read-only checker verifies from
`GOAL.md`, `BETS.md`, and code that `Ground:` sits at mechanism height (not a single guard,
local heuristic, or constant), that `Changes:` falsifies the prior `Ground:` (and any spent
ground), and that the bet obeys `## The means` and repeats no refuted lever. Reject any
pivot that only flips a local guard or tunes a parameter under the same mechanism.

A bet that changes the ground is judged by the benchmark or a figure of the bet, because a
score that belongs to the old ground favours the old ground.

## Forked bets

A bet that reaches the use cases by another means than step 1 names, or swaps the thing being
built for something borrowed, is a **fork**. A fork is never worked on the agent's own
decision, whatever standing rule says the agent decides alone, because it changes what the
product is.

- If another non-fork bet remains, log the fork (both shapes, their cost, and a
  recommendation) under `## Decisions` in `GOAL.md` and keep working the non-fork bet.
- Only when every remaining bet is a fork, write it under `## Open question` in `GOAL.md` with
  both shapes, their cost, and a recommendation, and end the turn.

## Fresh-reader review after three ended bets

While pre-track `Changes:` verification already gates each post-bet pivot, also hand the
ground to a periodic step-back audit when three bets have ended since the last review, and on
a resumed folder with three or more that no reader has judged. The
brief names `## Operator's words` first, `BETS.md` second, and `## Spent bets` third, and
carries no idea for the next bet. It asks three things:

1. Which design choice the most ended bets left standing, with their names.
2. Whether each `Changes:` line came true in what was built.
3. Which remark about the approach no bet has answered.

A bet whose `Changes:` line did not come true stood on the old ground. Copy the answer under
`## Spent bets` with its date. The reader judges and stops there. One who goes on to choose
or steer a bet has become a worker, and the next review goes to a new reader.

## Reviving dead lines in TRIED.md

A line in `TRIED.md` is as dead as the measure that killed it. When the cause answer or the
measure has changed since a line was written, a line whose verdict rested on the old one
returns to `TRACKS.md` with a check on the new one.
