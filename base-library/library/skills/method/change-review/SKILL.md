---
name: change-review
description: "Load before reviewing any code diff or pull request, or when judging review comments. Sends one narrow reader per kind of defect across the diff and its direct blast radius, then proves each candidate against the code before it is reported."
tags: [standards, review]
---

# Change review

A line-by-line reading of a diff misses two classes of failure. The first class hides one hop outside the edited lines: an unguarded request key, a broken twin handler, an orphaned listener in the file that gave up state, or a lossy enum round-trip. The second class comes from misguided review feedback: punishing cohesive refactors, demanding micro pull requests, or trading root-cause design for a symptom patch.

A third class comes from the reader. One reader holding every check in one pass applies the first checks with care and the last ones thinly, and stops looking once it holds a few findings.

This skill gives each kind of defect its own reader, proves every candidate against the code and holds every finding against long-run code health. It names no language, framework or product. Repository skills and project memory supply local rules.

## The review, in four steps

1. **Map the change.** Read `git diff --stat`, the log of the range and the story or description behind it. Write what the change means to do in one paragraph. Done when each changed file is listed with the readers of [references/readers.md](references/readers.md) whose surface it touches.
2. **Send every reader that applies, all at once.** Start one subagent per reader in a single message, so the readers run in parallel and none sees another's findings. The logic reader always runs. Give each subagent the diff range, the paragraph of intent, the scope rules below and its own section of `references/readers.md`, pasted whole. Each reader reports every candidate it can point at as `path:line`, the input or sequence that triggers it, and what breaks. A reader that finds nothing says which checks it ran. Done when every reader sent has replied.
3. **Prove each candidate.** Merge candidates that name the same line and cause. Start one fresh subagent per remaining candidate, in a single message. It gets the candidate and the diff range, and none of the reader's reasoning. It reads the code and tries to show the candidate is false: a guard that already covers it, a caller that never passes that input, a test that pins it. It replies `confirmed` with the trace from input to wrong outcome, or `refuted` with the line that refutes it. Done when every candidate carries one of the two words.
4. **Report the confirmed.** Hold each confirmed finding against the restraint rules below, then list the survivors, most damaging first: `path:line`, the trace, the repair. Name the readers that ran and the count each raised and kept.

When the caller has its own step that decides candidates, stop after step 2 and hand back the merged candidates.

## Scope of the review

Every reader starts from the changed hunks, then reads one hop outward wherever the change moves a contract:

- Read every direct caller when a function signature, error text, return shape or default changes.
- Read symmetric counterparts in the same module or workspace when the diff fixes a flaw, tightens a check or updates build and test flags: create and delete, provision and deprovision, sibling packages, and CI versus local runner branches.
- Read the full file of any component or module from which state, listeners or helpers were extracted.
- Search the whole tree for every switch, map, serializer and test table over any enum, union, capability or status the diff adds or reinterprets, and name every switch or helper in the handler chain that omits the new variant.

Unrelated pre-existing defects outside that blast radius stay out of scope. Defects inside that blast radius belong to this review even when their line was not edited.

## Restraint and long-run code health

Good review protects the codebase from both defects and fragmentation. Apply [[whole-first]] and [[root-cause]] before reporting structural criticism or acting on external review comments:

- **Never punish cohesive cleanup.** Helper extractions, type cleanups and root-cause simplifications inside modules the change already touches reduce tech debt, whether stated in `## Non-Functional Acceptance Criteria` or done to keep the touched module clean. Never flag them as out of scope and never ask to split them into micro pull requests or separate stories unless they introduce a behavioural bug. When `## Non-Functional Acceptance Criteria` names a refactoring, consolidation, compatibility or performance bar, verify the change delivers it cleanly.
- **Prefer root-cause fixes over symptom patches.** When a defect sits in code the change reshapes, recommend fixing the cause cleanly in place rather than adding a special-case branch, a boolean guard or a micro follow-up ticket.
- **Verify external comments before acting.** Treat any human or automated review comment as a claim to test against the code, runtime rules and sibling repositories. Reject suggestions that rest on a false premise, break a boundary or trade clean structure for smaller diff line counts.
