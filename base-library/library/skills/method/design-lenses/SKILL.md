---
name: design-lenses
description: "Load before a design leaves its designer: a milestone before approval, a system design before its slices, or any design that holds a collection, keeps a copy of remote data, calls a remote service or draws a screen. Bounds the design to what the request changes, runs each lens on the use cases that change, and gives every limit one answer: carried by a mechanism that exists, designed, inherited from today, or accepted with its cost."
tags: [design, planning, review]
---

# Design lenses

A design fails its person at a limit nobody looked at. The collection outgrows what the design
loads. The copy on screen is an hour old and says nothing. The remote service refuses the
hundredth call. A field has no name a screen reader can say.

A design also fails its owner when it designs every limit it can find. The lenses find limits
in proportion to the surface they look at, not to the request. Run them on the whole product
and a three-line request comes back as a release. So this skill looks only where the request
changes something, and it gives every limit one of four answers:

- **Carried.** A mechanism the product already has handles it. Write one line, the trigger and
  the message the person reads. It adds no use case, no route and no design.
- **Designed.** No mechanism carries it. Write a decision in one line the next reader can
  reverse, the state the person sees in their words, and the proof that shows the state in the
  running product.
- **Inherited.** The request leaves this behaviour alone. Name today's behaviour in one clause.
- **Accepted.** The limit is real, and designing it costs more than it is worth to this
  request. Name what the person meets, who pays, and the sign that would reopen it.

A designed decision with no state is a hidden limit. An accepted limit is a visible one. The
owner reads it in the design and can ask for it.

## 1. Frame the person and the delta

Run [[whole-first]] question 1: the root-need chain, the frame and the scenario. Run the
scenario on the person's largest real data, their slowest connection and their busiest moment.
Write each of the three as a number in the frame. A number you do not know is a guess with its
source. It is never a blank.

Then write the **delta**: one line for each behaviour the request adds or changes, in the
requester's words. The delta bounds every later step. The root need explains the delta. It
never widens it. A behaviour no delta line names is inherited.

Then write the **simplifying assumptions**, one line each: what the design takes as true of the
person's use, what it leaves out because of that, and what they meet when it does not hold. Take
them from the frame. "A person keeps a few hundred records, so the list loads whole. Past a
thousand, it opens slowly." They are accepted limits the owner can reverse.

Done when: the frame names the person, their moment, and the largest, slowest and busiest
case, each with a source tag, the delta lists what the request changes, and the assumptions
say what the design leaves out.

## 2. Split into use cases

Run [[manual-first]] steps 1 to 3 on the routes that pass through a delta line. Find or write
the manual, number its rules, and list those use cases with their routes. Then look for these
situations when a delta line makes them reachable:

- the person on the largest data the frame names,
- the person who comes back after time away, to data that changed under them,
- the person when the remote side is slow, refusing or gone,
- the person whose action fails halfway, or who cannot tell whether it happened.

A situation is not a use case. It happens inside one. When a mechanism of the product carries
it, write its one line on the contract item that meets it. It becomes a use case only when it
needs a mechanism the product does not have, and that use case belongs to the mechanism. Every
feature that reuses the mechanism adds no other.

A route the delta does not touch is not a use case here, even when it has the same limit.

Done when: every rule the delta adds or changes is cited by a route. A carried line needs none.

## 3. Run every lens on the changed steps

Run each lens in [references/lenses.md](references/lenses.md) on each use case, at the steps
the delta adds or changes. The lenses are **Size**, **Freshness**, **Load**, **Failure**,
**Person** and **Interface**. Write the answers as a grid, one row per use case and one column
per lens. A lens that does not touch a use case gets "does not apply" and a one-clause reason.

For the Failure lens, run [references/failure-modes.md](references/failure-modes.md) on the steps
the delta adds or changes that call, write, wait or read input. It designs a mechanism only where
none carries the failure.

Choose **Carried** when a mechanism handles the limit. Choose **Accepted** when the limit
predates the request and the request does not make it worse, or when few people would meet it and
it costs them nothing they cannot get back. Choose **Designed** only for what is left. List each
accepted limit under the design's accepted tradeoffs.

A designed answer that adds a rule adds it to the manual. A designed answer that adds a state
adds it to the route of its use case.

Done when: the grid has no empty cell, every answer is carried, designed, inherited or accepted,
and each step of the failure modes meets its own done line.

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

A rule whose fourth why reaches no link of the chain serves nobody. Cut it. A rule that serves
the root need and no delta line goes to **Found, not taken**, a list for the owner, and leaves
the design. Then run [[manual-first]] step 4 on every rule the lenses added. A mode, a setting
or a fallback earns its line when two use cases need different behaviour. Otherwise choose one
behaviour.

Done when: every use case has four linked whys ending on a consequence the person notices, and
every rule that failed them is cut, changed or found and not taken.

## 5. Travel and judge

Run [[self-grill]] on the delta. It grills each component, has three small models say back each
manual, and has a product manager challenge the mockups with the lens questions. It traces every
control to a rule and every value to a stored field with
[screen-trace.md](references/screen-trace.md). Then run [[whole-first]] question 3, so a fresh
judge walks the scenario through the design and its mockups. No brief carries the grid or the
reflections. Every brief carries the delta.

A reshape the judge returns outside the delta goes to Found, not taken.

Done when: every component and manual of the self-grill passes, and every reshape inside the delta is applied
or sent to the owner as one question.

## 6. Put each answer where its reader looks

- **Decisions** go where the design keeps its decisions: the system design page the choice
  shapes, a book decision, or the milestone record. A milestone's architecture decisions state only the
  choice and its reason.
- **States** go into the manual's route and the mockup they belong to. A failure
  mechanism is one state, and the mockup draws it once, where it is defined. A milestone
  journey stays prose.
- **Carried lines** go into the failure modes of the contract item that can fail.
- **Proofs** go into the manual's use cases or the story of the slice. A milestone's acceptance names
  only the outcome the person sees.
- **Accepted tradeoffs** and **Found, not taken** go into the design, one short line each, where
  the owner reads them before approval.
- **The grid and the reflections** go into the session's result, or into the milestone's
  `artifacts/design-lenses.md`. The design links them.

A story written from the design carries the decisions of the delta lines it covers. The rest
stay in the design, and the story links it.

Done when: every answer sits in its section, and the design links the grid.

## Smells

- The design holds an epic, a journey or a decision that no delta line names.
- The design accepts nothing, or states no simplifying assumption. Every limit it found became work.
- A use case, a route or a mockup state exists for a failure an existing mechanism carries.
- Two features each design their own way to report the same kind of failure.
- A limit that predates the request is designed, and the request did not make it worse.
- A cap, page size, timeout, retry count or cache lifetime the request adds appears as a number
  with no state.
- A count, a total or "all" is computed over a collection the design loads in part.
- A copy of remote data the request adds has no answer to how old it may be.
- A local operation returns a result the person reads as the remote truth.
- A delta line is answered for one screen and not for the sibling screens that hold the same data.
- A setting exists so that both answers can ship.
- A control on a mockup serves no rule, or a value on it has no stored field.
- One stored field shows under two labels or two formats across screens.
- A proof tests the mechanism, such as a page size, and not what the person sees.
- An error state reads "Something went wrong": it names neither what failed nor what is kept.
- A failure loses the person's input, or a retry repeats a write that may have landed.
- The failure states are one per status code, not one per way out.
