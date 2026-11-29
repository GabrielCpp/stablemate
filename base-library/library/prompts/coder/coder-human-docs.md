---
description: "Write and verify the human documentation for one delivered story, from the project's README and first run to the changed task."
argument-hint: "<story-id>"
---

# Human docs for story $ARGUMENTS

Give the person using this version a way to start the product and do the task the
story changed. Write the instructions in the product checkout. Coder owns story status.

## Find the reader's task

Resolve the story and its evidence with `ostler path story $ARGUMENTS` and
`ostler path spec $ARGUMENTS`. Read its criteria, the affected service book and
decisions, the story's own changes and their QA results. Identify the shipped revision
in each owning checkout. Keep concurrent edits out of the story's claims and commits.

Start at the README as a newcomer, then at the usual guide as a returning reader.
Name the reader, what they came to do, what they need before they start, and what
they can see when they succeed. Include changed setup, renamed or removed actions,
and recovery when the reader now needs it.

## Write where people look

Use {{ skill_link("ostler-repo-docs") }} for placement. If a usable product lacks a
first-run entry, write the minimum README: what it does, prerequisites, supported
launch or first use, and the first recognizable result. Update the existing task guide
or add a linked page if the task needs one. Follow the route across repositories
when the reader starts somewhere other than the changed service. Keep test reports,
story history and implementation details in their existing homes.

If the entry and task are already covered, cite the section and check it. For an
internal change, give the reason the reader's actions stay the same. In either case,
fill a missing first-run entry for a usable product.

## Revise and try it

After drafting, apply {{ skill_link("revise-docs") }}. Verify commands, paths, labels,
prerequisites and links against the delivered product. Ask a fresh reader to start at
the normal entry with the task and the checkout. They follow the published steps and
report where they arrived. Reuse QA evidence when it observes the same action, on the
same revision, under the documented conditions.

Repair misleading prose and repeat the affected check. Return a product failure to
the story owner with the action, expected result and observation. Record anything
that requires an unavailable environment as unverified. Commit verified docs by path
with the story trailer under the repository's conventions. Report the entry, the task,
the observed result and any proof still owed.
