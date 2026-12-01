---
description: "Review a branch's whole diff, or a plan before it is built, and report the findings without triage or fixes. The coder review step by hand, to compare against what a run's reviewer filed."
argument-hint: "<base-ref | plan.md> [story-id]"
---

# Review $ARGUMENTS

This command is the reviewer the coder `dev` subflow dispatches, run on its own. Use it to
check what a run's review should have found, or to review a plan before anyone builds it.
You edit nothing. You report findings and stop.

`$ARGUMENTS` holds the target, then an optional story id.

- A path to a markdown file is a plan. Review it as section 2 says.
- Anything else is a git ref. Review the diff from it to `HEAD` as section 1 says. With no
  target, the ref is the repository's default branch.
- A story id names the acceptance criteria the target answers to.
  `ostler path story <id>` names the story file, and `ostler path spec <id>` names its
  spec folder.

Load {{ skill_link("change-review") }} and the skills the repository's instruction files name
for the touched paths.

## 1. A diff

Read the story's `## Acceptance Criteria`, its `## Non-Functional Acceptance Criteria` and
the `plan.md` in its spec folder when a story id was given. Inspect `git diff --stat`,
`git diff <ref>...HEAD` and the working tree's `git diff`. Run `ostler search` on changed
capabilities, types, endpoints, components and domain terms when `ostler` is configured so
recorded product pages and service book decisions inform your reading from the start. Read one
hop outward across the change's direct blast radius: direct callers of changed functions,
symmetric sibling handlers or workspace configs when an invariant applies to the pair, full
files where state or helpers moved out, and every switch or map over a touched enum or
capability. Unrelated pre-existing issues outside that blast radius stay out of scope.

Size the review to the diff. Under 400 changed lines, review it yourself. Beyond that, split
the lenses below across up to five reviewers with none of this session's context, one or
two lenses each.

- **Bugs and blast radius.** Run every applicable check in {{ skill_link("change-review") }}:
  trust boundaries, authorization completeness, idempotency on redelivery, forward-compatible
  round-trips, interrupted state lifecycles, extraction leftovers, hot-path I/O and diff
  hygiene.
- **The book and project memory.** A changed behaviour that a service book, product page or
  recorded decision states otherwise. Run `ostler search` on changed capabilities, endpoints,
  components and domain terms, then run `ostler book search` and `ostler book explain` on
  service book matches, and quote the claim the change breaks.
- **The standard.** A rule an installed coding standard states, quoted.
  {{ find_by_tags("standards") }}
- **Local guidance.** A comment or instruction file near a changed path whose rule the
  change breaks, or a non-obvious invariant warning the diff deletes while its hazard remains.
- **Reuse.** Added code that repeats code the tree already has. Search the whole tree by
  name and synonyms, by the behaviour in the domain's words, and by the signature's shape.
  The finding names the code the added lines repeat.
- **The spec.** A functional or non-functional acceptance criterion the code does not meet,
  including refactoring, deduplication, compatibility or performance obligations in
  `## Non-Functional Acceptance Criteria`, or behaviour the plan promises and the code does
  not deliver. A walk entry whose Observed line the code or its tests do not bear out.
- **Test integrity.** A criterion with no test that would fail without the change, a subset
  assertion where exact set equality is needed, deleted baseline coverage, a test coupled to
  production-only build artefacts, a mock that hides the behaviour, or a weakened check.

## 2. A plan

Read the plan, and the story's acceptance criteria when a story id was given. Then read the
code the plan names, and check each claim the plan makes about the tree against the tree.

- **Coverage.** A criterion no step delivers, or delivers only in part.
- **The tree.** A file, symbol, route, table or service the plan names that the tree lacks
  or has under another name or shape.
- **Contradiction.** A step that breaks behaviour existing code relies on.
- **Order.** A step that depends on one after it.
- **Verification.** A declared test or command that cannot run as written, or a behaviour
  change with no test that would fail without it.
- **Data.** A stored-format change with no migration, or a migration that loses data.

## 3. Report

Score each candidate from 0 to 100 for how sure you are the defect occurs as described. Report
only those at 80 or above. Confidence measures whether the runtime, security, compatibility,
performance or hygiene defect happens, not whether the author wrote the code on purpose.
Report pre-existing fallback mappings that this change newly activates, stray config or
scratch files added in the diff, uncached per-request reads added on hot paths, and transition
latches gated solely on animation completion events. These are not findings: an unrelated
pre-existing issue outside the blast radius, a nitpick, what a linter or type checker catches,
a different design that would also work, a change the story asks for, and a cohesive refactor,
helper extraction or root-cause cleanup in touched files that introduces no defect. Never flag
in-scope cleanup to demand a separate story or micro pull request.

Report the findings as a numbered list, most certain first. Each one names:

- **Target**: `repo/path:line` for a diff, the section or step for a plan.
- **Issue**: the defect and what it breaks.
- **Repair**: the change that removes it.
- **Category**: `Bug`, `Standard` or `Reuse`.
- **Score**: 80 to 100.

**Done when** every lens has been applied to the whole target and each finding carries all
five fields.
