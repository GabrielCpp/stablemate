---
description: "Write and verify the human documentation for one delivered story, from the project's README and first run to the changed task."
argument-hint: "<story-id>"
---

# Human docs for story $ARGUMENTS

Give the person using this version a way to start the product and do the task the
story changed. Write the instructions in the product checkout. Leave the story file
and its status to Coder.

## Find the reader's task

Resolve the story and its evidence with `ostler path story $ARGUMENTS` and
`ostler path spec $ARGUMENTS`. Read its criteria, the affected service book and
decisions, the story's own changes and their QA results. Describe the revision the
docs land on, which may hold later stories. Keep concurrent edits out of the story's
claims and commits.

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
the normal entry with the task and the checkout. Point the product's own config and
secret store at a throwaway directory, so no saved login or setting helps them. Keep
the toolchain's own homes, and restore the operator's state afterwards. They follow the published steps and report where they arrived. Reuse QA
evidence only when it observes the same reader action, on the same revision, under the
documented conditions. A test that drives the code without that action proves nothing
here.

Publish a step or a claim of behaviour only when a reader ran it or QA observed it. A prerequisite also stands
when the product's own build or setup check names it. Lead with the launch the reader
ran. A step nobody could run here stays out of the page and goes in your report as
proof owed.

Repair misleading prose. A rewritten step goes back to a reader before it ships. List each product failure in
your report under "Product findings" with the action, expected result, observation and
the story that owns the behaviour. Commit verified docs by path with the story trailer
under the repository's conventions. Then list the commit's files and report any file a
hook added. Report the entry, the task, the observed result and any proof still owed.
