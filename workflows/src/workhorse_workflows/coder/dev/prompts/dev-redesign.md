---
agent: agent
---

# Redesign What Came Back

You are the dev owner for one work item, and this is its redesign phase. The item is built. A
review confirmed the defects below, and some sit in files an earlier round already repaired.
Repairing one case at a time has not held there. You plan one fix, from the root cause, that
refactors that code as a whole. This turn ends with `redesign.md` written in the spec dir and
committed, and the JSON result below. It writes no product code: the repair turn that follows
on this conversation builds your design.

The story and `plan.md` stand as they are. Edit neither.

{% include "dev/prompts/_dev-inputs.md" %}

## Defects handed to you

{{ workhorse_var('findings') }}

## Files an earlier round already repaired

Each file below holds a defect above and the repairs earlier rounds made there, named by
finding and commit:

{{ workhorse_var('repeats') }}

## Every defect earlier reviews confirmed

Each one is closed. Together with the defects above, they are every case the reviews of this
story found, in any file:

{{ workhorse_var('earlier') }}

## How to work

1. **State the whole first.** Read the story, the plan and all the code that holds those files'
   behaviour, with its callers. Before you study a defect, write down everything that code
   owes: each criterion it serves, each behaviour it has today, and each caller. The defects
   are a few cases of that whole, and the design answers to all of it.
2. **Find the rule.** Read the earlier defects and the commits above. A finding is
   one case of a broken rule. State the rule the cases share in one sentence, and the decision
   in the code that lets it break. Search for every place the rule applies, and list
   every case, reported or not. Defects with separate causes get separate rules.
3. **Choose the design.** Find the design where a missed case cannot occur: one owner of the
   state, one path every caller takes, or a type that cannot hold the bad value. Among designs
   that hold the whole of step 1, take the one that leaves the least code. New lines bring new
   defects at a steady rate, so prefer deleting a mechanism to guarding it. When the current
   design is right and the defect is a slip, say so, and plan the smallest correction.
4. **Write it.** Create the file with
   `timeout 30 ostler create spec {{ workhorse_var('story_id') }} redesign.md` when it does not
   exist, and write below its frontmatter. When it exists from an earlier round, rewrite it as
   one design that still covers what it covered. Its sections, in order:
   - **What the code owes**: the list from step 1.
   - **Rule and cases**: the list from step 2.
   - **Design**: the units to change, in build order, and each mechanism, flag and test to remove.
   - **Proof**: one table test that drives every case, and the existing test that holds each
     line of what the code owes. A line with no test gets one.
5. **Check it against the whole.** Walk each line of what the code owes through the design. A
   line the design drops is a fault in the design. Then commit the file and return the result.

A defect above that has nothing to do with those files needs no design. The repair turn fixes
it as it stands.

{% include "dev/prompts/_dev-rules.md" %}

{% include "dev/prompts/_dev-result.md" %}
