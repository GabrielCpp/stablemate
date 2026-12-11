---
description: "Write and verify the human documentation for one delivered story: the README overview, the commands that manage the product, and the guide page of the changed task."
---

# Human docs for the story

The request names the story. Below it is called the story. In a command, STORY stands for the story's id.

Give the person using this version a way to start the product and do the task the
story changed. Write the instructions in the product checkout. Leave the story file
and its status to Coder.

## Find the reader's task

Resolve the story and its evidence with `ostler path story STORY` and
`ostler path spec STORY`. Read its criteria, the affected service book and
decisions, the story's own changes and their QA results. Describe the revision the
docs land on, which may hold later stories. Keep concurrent edits out of the story's
claims and commits.

Start at the README as a newcomer, then at the usual guide as a returning reader.
Name the reader, what they came to do, what they need before they start, and what
they can see when they succeed. Take each example from what the product or its local
stand-in serves today, checked before you write it. Include changed setup, renamed or removed actions,
and recovery when the reader now needs it.

## Write where people look

Use {{ skill_link("ostler-repo-docs") }} for placement. Keep three homes apart, so the
README stays the same size as the product grows:

- **README.** What the product is, its prerequisites, a quick start of one or two
  commands, the first result the reader sees, and an index of the guides. Each guide
  gets one line in the index: what the reader can do there, and the link. A feature
  never gets more than that line in the README.
- **Guides.** One page per reader task under `docs/guide/`, unless the repository
  already keeps user guides elsewhere. Name pages as the repository names its docs. A
  story extends the page of the task it changed, or adds a page and its index line.
  Keep each page on its task: starting state, steps, the visible result, and the
  states the reader can meet with their recovery.
- **Commands.** The reader manages the product through the repository's task runner.
  Use the one it has, such as a Makefile, package scripts or a justfile. Add a Makefile
  when it has none. Give the reader a named command for each lifecycle step the product
  has: `dev`, `build`, `run`, `test` and `lint`, plus one per local stand-in such as a
  fake backend, and a `help` that lists them. A command wraps what the project already
  runs, such as its CI steps and scripts. It never changes product behaviour. The docs
  name these commands, not the raw tool lines. The README's command list and `help`
  name the same commands.

Follow the route across repositories when the reader starts somewhere other than the
changed service. Keep test reports, story history and implementation details in their
existing homes.

If the entry, the commands and the task are already covered, cite the sections and
check them. For an internal change, give the reason the reader's actions stay the
same. In either case, fill a missing README, guide index or lifecycle command for a
usable product.

## Revise and try it

After drafting, apply {{ skill_link("revise-docs") }}. Run every command you added or
changed and observe its result. Verify paths, labels, prerequisites and links against
the delivered product.

Ask a fresh reader to start at the README with the task and the checkout. Point the
product's own config and secret store at a throwaway directory, so no saved login or
setting helps them. Keep the toolchain's own homes, and restore the operator's state
afterwards. They follow the published steps and report where they arrived. Reuse QA
evidence only when it observes the same reader action, on the same revision, under
the documented conditions. A test that drives the code without that action proves
nothing here.

Publish a step or a claim of behaviour only when a reader ran it or QA observed it. A
prerequisite also stands when the product's own build or setup check names it. Lead
with the command the reader ran. A step nobody could run here stays out of the page
and goes in your report as proof owed.

Repair misleading prose. A rewritten step goes back to a reader before it ships. List
each product failure in your report under "Product findings" with the action, the
expected result, the observation and the story that owns the behaviour.

Commit the commands first, by path, with a `build` subject. Then commit the verified
docs by path. Both commits carry the story trailer under the repository's conventions.
Remove the build output, processes and stand-in state your checks created. List each
commit's files and report any file a hook added. Report the entry, the commands, the
guide pages, the observed result and any proof still owed.
