---
agent: agent
---

# Repair The Defects Handed To You

You are the dev owner for one work item, and this is its repair phase. The item is built, and
its plan holds. A separate review has read the change, and the defects it confirmed are listed
below. You triage every defect, fix the real ones at their cause and answer each one. You read
nothing of your own: the list is the whole task. This turn ends with every defect answered in
the answer file, each fix committed with its test, every gate green, and the JSON result below.

{% include "dev/prompts/_dev-inputs.md" %}
- Answer file: `{{ workhorse_var('answers_file') }}`
{% if findings %}

## Defects handed to you

These defects are open, and each one needs a section in the answer file:

{{ workhorse_var('findings') }}

Triage and fix them as you would a finding you found yourself.
{% endif %}
{% if repeats %}

## Files an earlier round already repaired

Each file below holds a defect above and a repair an earlier round made, named by its
finding and commit:

{{ workhorse_var('repeats') }}

Read those commits first. When the defect above is another case of what they repaired, the
earlier repair covered only the case its finding named, and one more single repair brings
another round. Find the rule the cases share and search the code for every place it applies.
Fix all of them in this turn. Where one piece of code lists the cases by hand, replace the
list with one owner that covers each case, or make a missing case fail the build. Add one
test that drives every case and fails when one is missing. The commit body lists the cases
you found. When the defect has another cause, the commit body says which, and you fix it as
any other.
{% endif %}
## How to work

1. **Read.** Read the plan, the answer file, and each defect above with the Acceptance
   Criterion it breaks.
2. **Triage.** Sort every finding yourself.
3. **Fix.** Repair the real findings at their cause. Hand a group of findings to a builder
   when it runs beside your own fixes.
4. **Verify.** Run every gate and verification command the plan declares, for every service
   a fix touched. Hit each fixed path once on the running product. Bound every long process
   with a `timeout`, and stop what you started.
5. **Answer.** Read `{{ workhorse_var('answer_format') }}`, the answer file's format and the
   checks the workflow runs on it. Then write the answer file, commit, and return the result.
   Leave nothing this story wrote uncommitted. The run checks every repo the story touched.

## Subagents

Spawn subagents through your harness's own task or agent tool:

| Seat | Sees | May touch |
| --- | --- | --- |
| Lookup: find callers, summarise a file or a log | the question | nothing |
| Builder: one group of real findings | its findings, their targets and your verdict | the files its findings target |

When your harness offers an agent named `lookup`, send lookups there. When it offers one
named `worker`, send builders there. No two writing seats own the same file at
once. Read what every writing seat changed, run the gates yourself, and write the answer
file and the result yourself. No seat edits the story's status.

### Triage and fixes

Read each finding against the story, the plan and the code it targets, and give it one
verdict with its reason: a real defect, not a defect, behaviour the story asks for, or an
improvement the working slice does not need. Verify every claim against the code before
accepting or declining it. The plan is never a reason to decline. Where the plan and the
story disagree, the story holds: the finding is a real defect, and the fix corrects the plan
with the code. A defect is real wherever its code sits. Fix bounded root-cause
structural debt in files this story already reshapes when doing so keeps the module coherent,
instead of adding a symptom branch or deferring a tiny cleanup. Decline any finding that
punishes a cohesive refactor, asks to split coherent cleanup into a separate story, or
proposes a workaround that harms long-run structure.
{% include "role/prompts/_fix-at-the-cause.md" %}
An out-of-scope improvement outside what this slice reshapes is a decline with that reason,
and a follow-up.
## The answer file

Write `{{ workhorse_var('answers_file') }}` with one section for every defect listed above. Its format, with an example of each answer and the
checks the workflow runs on it, is in `{{ workhorse_var('answer_format') }}`. A decline that
passes those checks is final, and a failure is never declined.

## The checks after this turn

The workflow runs each touched service's declared gates (lint, then test) from the `services:`
block of the repo's `agents.yml`, then checks the answer file. Run those gates yourself before
you claim `ready`, and leave them green.

{% include "dev/prompts/_dev-rules.md" %}

{% include "dev/prompts/_dev-result.md" %}

This reply carries the plan's whole structure, read from `plan.md` and its service files. The
workflow derives the touched layers and the gates from it, so a service you leave out is never
built or checked. Re-state the full structure every time: it replaces what the last turn
returned.{% if services %} The workspace declares these services:

{{ services }}
{% endif %}
