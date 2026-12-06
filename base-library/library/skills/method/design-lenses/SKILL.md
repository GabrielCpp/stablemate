---
name: design-lenses
description: "Load before a design leaves its designer: a milestone before approval, a decompose note before its slices, or any design that holds a collection, keeps a copy of remote data, calls a remote service or draws a screen. Splits the design into use cases, runs each lens on each one, designs every failure mode of each step and reflects on each, until every limit and every failure has a decision, a state the person meets and a proof."
tags: [design, planning, review]
---

# Design lenses

A design fails its person at a limit nobody looked at. The collection outgrows what the design
loads. The copy on screen is an hour old and says nothing. The remote service refuses the
hundredth call. A field has no name a screen reader can say. Someone took each of these as a
decision, or skipped it, and none of them was a state the person could see.

This skill makes every limit visible before anything is built. It splits the design into use
cases, runs each **lens** over each use case, and reflects on every answer. A lens is a set of
questions about one kind of limit. A lens answer is done when it has three parts:

- **Decision.** What the design chose and why, in one line the next reader can reverse.
- **State.** What the person sees when the limit is reached, in the person's words.
- **Proof.** The check that shows the state in the running product, at the person's boundary.

A decision with no state is a hidden limit. A state with no proof is a hope.

## 1. Frame the person

Run [[whole-first]] question 1: the root-need chain, the frame and the scenario. Run the
scenario on the person's largest real data, their slowest connection and their busiest moment.
Write each of the three as a number in the frame: the largest collection, the slowest round
trip, and how many people act how often. A number you do not know is a guess with its source.
It is never a blank.

Done when: the frame names the person, their moment, and the largest, slowest and busiest
case, each with a source tag.

## 2. Split into use cases

Run [[manual-first]] steps 1 to 3. Find or write the manual, number its rules, and list the use
cases with their routes. Then add three use cases the lenses need, when the manual lacks them:

- the person on the largest data the frame names,
- the person who comes back after time away, to data that changed under them,
- the person when the remote side is slow, refusing or gone,
- the person whose action fails halfway, or who cannot tell whether it happened.

Done when: every rule is cited by a route, and these four use cases have routes.

## 3. Run every lens on every use case

Run each lens in [references/lenses.md](references/lenses.md) on each use case. The lenses are
**Size**, **Freshness**, **Load**, **Failure**, **Person** and **Interface**. Write the answers
as a grid, one row per use case and one column per lens. A lens that does not touch a use case
gets "does not apply" and a one-clause reason.

The Failure lens is a table of its own. Run [references/failure-modes.md](references/failure-modes.md)
on every route: mark the steps that can fail, draw their modes from five sources, rank them by
what the person loses, design each with its detection, state, way out and proof, then fail the
way out. Load it whenever a route calls, writes, waits or reads input.

A lens answer that adds a rule adds it to the manual. A lens answer that adds a state adds it
to the route of its use case.

Done when: the grid has no empty cell, every answer has its decision, state and proof, and the
failure-mode table meets its own done line.

## 4. Reflect on each use case

Run [[self-reflect]] on each use case, with the root need from step 1 as the purpose.

1. **The moment.** Name the step of the route where the person meets the lens answers.
2. **What the design brings.** Write the rules and states there, in the words the person reads.
3. **Four linked whys.** Ask why the person needs this. Ask why of each answer, four times. The
   fourth answer names something the person notices, tied to a link of the root-need chain.
4. **Test against the purpose.** Picture the person travelling the route as written. Check that
   they reach the frame's Done without meeting a line from its Refuses. When they do not, change
   the rule and ask the whys again.
5. **How you would know.** Name the proof from step 3 as a moment in the running product.

A rule whose fourth why reaches no link of the chain serves nobody. Cut it. Then run
[[manual-first]] step 4 on every rule the lenses added. A mode, a setting or a fallback earns
its line when two use cases need different behaviour. Otherwise choose one behaviour.

Done when: every use case has four linked whys ending on a consequence the person notices, and
every rule that failed them is cut or changed.

## 5. Travel and judge

Run [[manual-first]] step 5, so a fresh small model travels every use case through the manual.
Then run [[whole-first]] question 3, so a fresh judge walks the scenario through the design and
its mockups. Neither brief carries the grid or the reflections.

Done when: the small model travels every use case with no question, and every reshape the judge
returned is applied or sent to the owner as one question.

## 6. Put each answer where its reader looks

- **Decisions** go where the design keeps its decisions: a milestone's architecture decisions, a
  design note's patterns, or a book decision.
- **States** go into the journey or the route they belong to, as required states. Each group of
  failure modes is one required state, and the mockup draws it.
- **Proofs** go into the acceptance, one line each, naming what the person sees.
- **The grid and the reflections** go into the design note, or into the milestone's
  `artifacts/design-lenses.md`. The design links them.

A writer who later splits the design into stories carries every lens decision a story's surface
touches into that story's criteria. Say so in the design, so the story's reviewer checks it.

Done when: every decision, state and proof sits in its section, and the design links the grid.

## Smells

- A cap, page size, timeout, retry count or cache lifetime appears as a number with no state.
- A count, a total or "all" is computed over a collection the design loads in part.
- A copy of remote data has no answer to how old it may be, and nothing tells the person.
- A local operation returns a result the person reads as the remote truth.
- A lens is answered for one screen and not for the sibling screens that hold the same data.
- A setting exists so that both answers can ship.
- A proof tests the mechanism, such as a page size, and not what the person sees.
- The grid has a column of "does not apply" with no reasons.
- An error state reads "Something went wrong": it names neither what failed nor what is kept.
- A failure loses the person's input, or a retry repeats a write that may have landed.
- The failure states are one per status code, not one per way out.
