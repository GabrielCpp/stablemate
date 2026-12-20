# Mechanism search and paper gates

Load this reference from [../SKILL.md](../SKILL.md) step 5 whenever selecting a first
mechanism with nothing built, recovering from a figure at its floor, resuming with an empty
`## Bet`, or replacing an ended bet.

Paperwork earns its time by killing weak candidates cheaper than a run. Check paid records
before launching any probe. When a short check on existing artifacts settles a fact a card
argues about, run that check and cite the reading. Never run a second checker round on
unchanged cards with no new fact between them.

## 1. Frame the goal (`FRAMINGS.md`)

Extract every premise from `GOAL.md`, `## Operator's words`, and command arguments in the
transcript. Protect three premise kinds from paraphrase: the end goal, rulings against
approaches, and the real runtime setting.

Write at least three framings in `FRAMINGS.md` using four moves. Name no mechanism or file
in a framing:

1. **Restate by analogy.** Pick at least three distant fields (physical or life sciences,
   crafts, communication or decision theory). Each independent reader maps the problem's
   parts onto its field, names what that field considers solvable or impossible, walks one
   real sample case through it, states coverage and exclusions, and names the cheapest
   decisive part. Drop synonyms that add no new axis.
2. **List the axes.** Compare the decompositions side by side. List every axis a reading
   must choose on: role, runtime input, output, judge, key-verb metric, redesign scope,
   and training-data source (when learning). Mark each axis **fixed** with the verbatim
   operator quote, or **open** with at least three distinct values (at least one unsupported
   by current code). Drop open values that break a fixed axis.
3. **Draw the rows.** Pick one value per open axis per row so any two framings differ on at
   least half the open axes. Avoid writing a "direct" row first. Ensure every clause of the
   goal appears as the verdict measure in at least one row. Screen each measure for proxies
   that read zero, stay constant, or reward only one recorded answer when others are valid.
4. **Write each row in isolation.** Give a fresh reader only the verbatim question, verbatim
   premises, project pointers, and its assigned row. It reads no other row or search output.
   A row agent reports failures and break-evens instead of repairing its own row or calling
   a defect harmless.

Merge any two framings that share input, output, and role. On refills after a dead search,
pass only the one-line status of past framings in `FRAMINGS.md`, never dead details.

## 2. Map the field (`FIELD.md`)

Read `BETS.md` and `TRIED.md` first. Exclude any candidate that keeps a spent ground,
repeats a recorded failure mode, or reuses a refuted lever. Load `brainstorm` and generate
before judging. Meet these counts in `FIELD.md`:

- At least three candidates per surviving framing and ten distinct mechanisms overall.
- Candidates differ in mechanism, never in size or tuning weights.
- At least three candidates absent from `TRIED.md`, at least two borrowed from another
  discipline, and one expected-to-fail wildcard with a sentence on why it might survive.
- Two controls: the current system unchanged, and the strongest mechanism-free baseline.

Write each candidate's expected gain (tied to a dimension or `PROFILE.md` line), cost to
test (its cap), and falsifiable kill result. Order `FIELD.md` by protected dimension, then
by expected gain over cost to test.

## 3. Gate each candidate on paper

Write a card per candidate containing:

- **Question's task:** verbatim input, output, and role from `GOAL.md`.
- **Method's task:** runtime input, output, and producer of each part in test and in use.
- **Training task** (when learning): input, target, pair source, and actual count on hand.
- **Judge:** what accepts a right output and rejects a wrong one.
- **Assumptions:** one per line, tagged operator-stated, checked, or assumed.
- **Input status:** each input marked fixed (world-supplied) or designed (search-chosen).
- **Defining parts:** for named borrowed methods, each required part marked built or omitted.

Pass every card through Gate 1 and Gate 2. When a card fails Gate 1, drop it with the
mismatch as its reason. When a card fails Gate 2, repair it once on paper or drop it and
log `did not work (on paper)` in `TRIED.md` with the failing check.

### Gate 1: answers the goal as posed

- **Role matches:** a component requested as author must write that output part itself. A
  lookup, ranker, or hint another component may ignore fails this gate.
- **Output fits means:** satisfies every use case and obeys `## The means`.
- **Input exists in use:** trace one real request to the input. Every designed input needs
  the same producer in use as in test, with cost per request recorded.

### Gate 2: can succeed when uncertain factors go its way

- **Identifiability:** every decided part of the output has a routed source in the input
  that fits size and budget. Check live streams and historical replays for future leaks.
- **Train equals test:** training pairs carry the same input and output shape as measured
  tasks, with a named writer per pair.
- **Judge accepts every right answer:** prefer functional checks (builds, tests, live runs).
  Test reference judges on recorded accepted outputs first and report rejection rates.
  Measure flip rates for model judges before trusting margins.
- **Judge rejects wrong answers:** test the unchanged state first (success checks must fail
  before and pass after). Test an output that does unasked extras. Keep unscorable cases in
  the denominator as failures.
- **Method fidelity:** build every defining part of a named method, or state the gap so a
  partial build never closes the method's name.
- **Data fits target:** count real data on hand in kind and volume, never published totals.
  Check test-set arrival rates and resolution-floor dates against the search schedule.
- **Compute fits claim:** price time, memory, software stack support, and build hours on
  the real machine. Never hide missing sub-check times as zero. State the smallest budget
  where signal separates from noise if the operator fixed the machine.
- **Ceiling covers workload:** build a table across sampled real cases from every body of
  work the operator named. An open axis value never silently drops real cases.
- **Operator levers used:** run `find-levers` when candidates only filter, rerank, or repair
  frozen inputs. Show how each card uses levers the operator explicitly named.

### Independent checker

Launch a fresh-context read-only checker (different model when available) holding only
verbatim operator words, `BETS.md`, the cards, code, and commands. Pass none of the
author's reasoning.

Its deliverable is a mismatch or cheat, never a vote. It checks Gate 1, Gate 2, `BETS.md`
exclusion, `## The means`, shared input-output-role duplicates, and whether any proposed
rule makes the goal unsolvable by construction. Recount disagreed classes from artifacts.
Every open finding must be a runnable predicate or cited code/record line. Author arguments
close zero findings. Block building until each finding is answered in writing or its
candidate dies.

## 4. Pick the survivor and build the thinnest prototype

Select the top surviving candidate in `FIELD.md`. Its cost to test is its **cap**. After a
death, pick the next survivor from a framing that is not a neighbor of the failed one.

Build the thinnest end-to-end run that performs the job once on the smallest input the goal
accepts. Build stages in data-flow order and run the whole path after each addition. Keep
everything read by Dimension 1 real. Replace non-critical stages with stubs, fixed inputs,
or hand steps, and list every one of them as unbuilt work for judgment. Allow hand steps in
a prototype and forbid them in the finished mechanism.

If a stage cannot produce what the next stage reads inside the cap, stop. Log
`did not work (built)` in `TRIED.md` with the stage and output mismatch, mark the candidate
dead in `FIELD.md`, and pick the next survivor.

## 5. Judge on the ideal path

Grade the prototype run against every dimension in order, citing evidence. Failure on a
non-buyable dimension kills the candidate regardless of other readings.

For time and money dimensions, draw the mechanism's ideal path: one pass per stage, no
retries, no hand steps, and no dead time. Label every stage term **measured** (citing the
run) or **assumed** (citing a rate card, vendor figure, or similar stage, else marked as a
guess). Price every stub, fixed input, and hand step as the stage that replaces it, never
at zero.

Return a surviving candidate to step 5 of [../SKILL.md](../SKILL.md): cite its prototype
evidence under **Its reach** and copy its ideal path to `PROFILE.md`. A rejected candidate
gets a `TRIED.md` line naming the sinking dimension. One short measurement costing under ten
percent of remaining cap may re-judge a candidate rejected on an assumed term alone. When
every surviving framing dies, log one death line per framing in `TRIED.md` and report the
negative with each reason.
