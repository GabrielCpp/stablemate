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
