---
name: hold-every-case
description: "Load before coding a feature, a bug fix or a review comment, when a fix would add a branch, a flag or a special case, or when asked for a simpler design that covers the whole. Lists every case with its rule, then builds the simplest code that holds them all."
tags: [process, testing]
---

# Hold every case

A fix aimed at the last failure looks right alone and adds a branch. Ten of them make code
nobody designed. This skill keeps one list of **cases** for the work and gives the whole list
to every coding pass, so each pass designs for all of them. The first build and the tenth fix
are the same pass.

## The loop

1. **List the cases.** Write one line per case: the rule, where the rule is approved, and an
   example. Take them from the request, the approved pages, the tests that stand today and the
   failure in hand. Done when every sentence of the request has its case and every case names
   its source. A case with no source goes through **Who approves a new case** first.
2. **Give each case its test.** Use the home the repo already has: its service book for what a
   caller sends and sees, an ordinary test for what a caller cannot set up. A rule over many
   inputs needs both, the examples for the caller and a table test on the part that owns it.
3. **Code once for the whole list**, with the pass below.
4. **Play every case.** Run them all, the ones that were green included. A red one goes back
   to step 3 with the whole list, never alone.
5. **Read what is new.** When all are green, hand the change and the list to one fresh session
   that wrote none of it. Ask it which case is missing, and give it none of your doubts. Check
   each finding against the code yourself. Then ask who
   meets it and what they lose. It joins the list, and step 3 runs again, when an approved source states
   the rule it breaks and both answers name something real:
   - **Who:** a person using the product the way many of its users do, or anyone when it
     crashes, loses power, fills its disk or does two things at once. An input only a few users
     would have joins only when they lose something they had. An input you can say how to make,
     and not who would have, is contrived.
   - **What:** they lose something they had or were told was saved, or they silently get
     something other than what was promised. An error message or a wait is no loss, unless the change
     refuses something that worked before it. That needs no other source.

   Something private reached by someone else always joins. Any other finding is reported as
   debt and the code stays, and so is one whose repair needs a limit or a refusal that no
   source states. After each later pass, a fresh session reads only the code written
   since the last reading, because a pass that answers findings can break what worked.
6. **Stop.** All green, with a reading that adds no case, is the exit. After four coding passes, stop and ask the person with the
   list: the cases or the design are wrong, and a fifth pass will not show which.

Keep the list where the next session finds it: the story, the plan or the tests themselves.
Show it with the result, each case beside the run that proved it.

## The coding pass

## Hold every case with the simplest code

A case is a rule the product must hold, with the source that states the rule. A criterion, a
claim of the book, a red play, a review finding and a bug report are all cases. An example shows
its rule and is never the whole of it. The work ends with the simplest code that holds every
case, the ones that pass today and the ones that are red.

1. **Read the whole.** Read the rules, the code, its callers and its tests before you choose
   anything.
2. **Work from the rule.** The code must hold the rule for the inputs its users have, the ones
   nobody reported included. When a case gives an example and no rule, find the rule in the
   source first.
3. **Choose the design as if the code did not exist.** Look first for one existing owner of the
   rule that you can ask instead of writing the rule again: the standard library, a maintained
   library, a table. Then keep what fits of today's code and delete the rest. A red case is a
   reason to rethink the code that owns the rule. It is never a reason to add a branch beside it.
   When a red case comes from code written to hold an earlier case, take that code out first.
   Then choose one design for both cases, and prefer the one with less code of its own.
4. **See it red, then green.** Run each red case before you change the code, and see it fail
   for the reason it gives. A case that passes already is not fixed by your change: say so.
5. **Compare with the source.** A rule over many inputs has a table test on the part that owns
   it, called through the function the rest of the code calls. Also compare the code with the
   rule's source once, on many inputs you did not pick by hand. When many
   users would have the input and notice the difference, go back to step 3. Any other difference
   is a tradeoff.
6. **Cut.** Every branch left has a case that fails without it. For a branch that has none,
   look for the person or the caller who needs it. Write their case, or delete the branch.
   Remove the comparison scripts too.
7. **Stay inside the cases.** Behaviour that no case speaks of stays as it is for the people
   and callers who have it. A tool version, a linter setting or a test limit moves only when a
   case fails without the move, and your report names each such move.

**State a tradeoff instead of building a far-fetched case.** More code needs an input
many users would have, or an approved page names, and a difference they would notice. A role the
product serves counts, however few hold it. When either is missing, keep the
simple code and write the tradeoff down as a decision: the rule, the input or the difference
left out, what happens to whoever meets it, and what holding it would cost. One short paragraph
covers a whole kind of input. Being exhaustive is no reason to add code. A
tradeoff never gives up something a user had or was told was saved, something private, or an
example a case names.

Two cases that contradict each other, or a case that contradicts an approved page, are a
question for the person who approved them. Never settle one in code.

## Who approves a new case

A failure or a finding often has no case yet. Climb until something approved covers it:

- **A rule states it.** Add the example under the rule and fix the code.
- **No rule states it and an approved outcome needs it.** Write the rule on the page that
  carries the outcome, then the case, then the code.
- **Nothing approved covers it.** Report it as debt. Code never makes a promise nobody asked
  for.
- **It contradicts something approved.** Ask the person who approved it.

A page or a decision you wrote during this work is your reading of an approved one. It approves
nothing, so judge the case by the words of the page it rests on. Write a rule as what a person
sees. How the code keeps it stays out of the page.

## Done

- Every case names its rule and its source, and ran green on the final code.
- Every red case was seen red before the change.
- Every branch the change leaves has a case that fails without it.
- Every tradeoff is written where the repo keeps its decisions, and named with the result.
- A fresh reader read every part of the final code, and each finding is a case or a line of debt.
