---
name: ostler
description: "Drive ostler: planning graph, QA plans, local stacks, service books, and cross-service views. Load when editing epics, stories, QA plans, stacks, or services/** books."
tags: [stablemate]
commit_checks:
  - run: scripts/check_staged_files.py
---

# Ostler

Load this skill when a workflow node, script, or prompt needs to read or mutate a repo's planning
docs (`docs/epics` and the story spec folders) — or when authoring a new
`workhorse` workflow that should integrate with the planning graph instead of hand-rolling its own
JSON state files.

`ostler` is a standalone, repo-agnostic tool (`pipx install stablemate`) that
operates relative to the current working directory (`-C/--chdir DIR` to point elsewhere). It is
**the one tool that reads and writes the graph** — never hand-edit `epic.md`'s `## Seeds`/
`## Stories` sections or allocate ids yourself; call ostler instead so structure stays consistent
while agents/humans author the prose around it. Use it two ways: the **CLI** for humans and
shell, and the **`from ostler import Ostler` Python API** for `workhorse` workflow scripts —
a script commands the graph in-process as a library, never by shelling out to the CLI and
scraping its JSON. Each face has its own reference below.

## Core model

**Ostler Story Shippability Principle:** Every story in the graph is a vertically sliced
unit of work **presumed to be shipped individually to production**. Each story transitions
the live system — code, service books, manuals, and system-design `## Contract` pages —
from one valid production state to the next. Multi-step migrations or interface evolutions
(**Expand -> Migrate -> Contract**) are sliced as separate shippable stories where each
story explicitly records its own public interface, manual behaviour, and book proofs (for
example: Story 1 expands with a temporary parameter and dual-write, Story 2 switches reads,
Story 3 removes the old path and temporary parameter).

Everything under `docs/` is markdown: a **Concept** is one `.md` file with a YAML frontmatter
block (only hard requirement: non-empty `type`) plus a markdown body. **Identity is the path**:
a Concept's id is its bundle-relative path minus `.md`.

There is **no** `seed.json`, `dependencies.json`, `inventory.json`, or epics queue. An epic's
seeds and its story dependency-DAG live entirely inside that epic's own `epic.md`.

| `type` | Location | Identity | Required frontmatter |
|---|---|---|---|
| `epic` | `<artifacts_dir>/epics/<epic-id>/epic.md` | the `id`, which names the folder; `slug` names it in commands | `type`, `id`, `slug`, `title` |
| `story` | `<artifacts_dir>/epics/<epic-id>/stories/<story-id>/story.md` | the `id`, which names the folder | `type`, `slug`, `status` |
| `spec.plan` / `spec.review` / `spec.qa` | `<artifacts_dir>/epics/<epic id>/stories/<story id>/spec/*.md` | path | `type` |

A story's spec folder is `spec/` inside its story folder, outside git. `ostler path spec <story-id>` prints the folder.

Everything else an agent writes outside the code also goes to the artifacts folder. Ask the command for the path, run from the code repository:

| Document | Lives under the artifacts folder at | Command |
|---|---|---|
| milestone folder | `products/<product>/milestones/NNNN-<slug>/` (`milestone.md`, `grills/`, `decisions/`) | `ostler path milestone <slug>` |
| repo-to-product binding | `services/<repo>/product.yml` (`product: <product>`) | `ostler milestone bind-product` |
| manual (folder per manual; non-current versions beside `manual.md` with `expires_when_done` + `replaced_by`) | `products/<product>/manuals/<slug>/manual.md` | `ostler path manual <slug>` |
| mockup (folder per mockup; non-current versions beside `mockup.html` with `<!-- ostler: expires_when_done=... replaced_by=... -->`) | `products/<product>/mockups/<slug>/mockup.html` | `ostler gc [--dry-run]` |
| product page, and the design of what the product does or produces (folder per page; nested sub-pages & sibling versions beside `page.md` with `ostler gc`) | `products/<product>/features/<slug-path>/page.md` | `ostler feature create\|edit <slug-path>` |
| system design page, for the shape of code a check enforces | `services/<repo>/systems/<system>.md` and the folder `<system>/` | `ostler path systems` |
| working notes, untracked | `notes/<repo>/<slug>/` | `ostler path notes <slug>` |
| a story's working notes, `notes.md` in its folder | the story's folder under the artifacts folder | `ostler path notes <story-id>` |

A story's code branch is `story/<story-id>` and its epic's is `epic/<epic-id>`. `ostler path branch <story-id>` prints the first, and `--epic` the second. A coder run merges each passed story into its epic branch and opens one PR per repo from it. `ostler env down <run-id>` brings down the stack copy a run leased.

`<product>` is `book.product` in the repository's `agents.yml`, else the repository's name. Repositories that name the same product share its pages, milestones and manuals. `<repo>` files what one codebase owns: its service books, register and notes.

A decision tied to one service is a file in that service book's `decisions/`. An answer that spans services is a product page. Read both with `ostler search <term> --kind decision|product`.

The milestones order the work: a milestone's `dependsOn` milestones first, then its `epics:` list in
order. `okf.milestone_epics()` returns that list. Several milestones can be `approved` or `authored` at
once, and `okf.select_milestone(status, name)` picks the one a run works. `create milestone --technical`
makes one that removes debt and changes nothing a person sees.

## Single-source-of-truth milestones, `ostler` CRUD, and material registry

Milestones hold **only** `milestone.md`, `grills/`, and `decisions/`. Manuals
(`products/<product>/manuals/<slug>/manual.md`), mockups
(`products/<product>/mockups/<slug>/mockup.html`), feature pages
(`products/<product>/features/`), and system designs (`services/<repo>/systems/`) live once in
their canonical folders — never duplicated under `M/target/`.

**Write all managed Markdown through `ostler` (full body via `stdin`, title & metadata via flags):**
`forbidden-shapes` blocks raw `Write`/`Edit` and shell redirects into managed Markdown inside
`ai-artifacts` so frontmatter, captioned `U<n>` links, and milestone registration never drift.
**Only HTML mockups inside `mockups/<slug>/` (plus service book `.py` files and `notes/`) are
free-form editable.**

- **`ostler create milestone <slug> --title "<title>"`** creates `milestone.md`, `grills/`,
  `decisions/`, and syncs `services/<repo>/product.yml`.
- **`ostler manual create|edit <slug> --services <book>... [--version <name>] [--expires-when-done <id>] [--replaced-by <file>] [--milestone <m>]`**
  reads Markdown body from stdin, enforces captioned `U<n>` links, writes
  `products/<p>/manuals/<slug>/manual.md` (or `<version>.md`), and registers it in `<m>`.
- **`ostler feature create|edit <slug-path> --title "<title>" [--version <name>] [--expires-when-done <id>] [--replaced-by <file>] [--milestone <m>]`**
  reads Markdown body from stdin, writes `products/<p>/features/<slug-path>/page.md` (or
  `<version>.md`; supports nested paths like `matching/ml-matching-system-design/dual-space-representation`),
  and registers it.
- **`ostler system create|edit <rel-path> [--milestone <m>]`** reads Markdown body from stdin,
  writes `services/<repo>/systems/<rel-path>`, and registers it.
- **`ostler mockup init <slug> [--version <name>] [--milestone <m>]`** creates
  `products/<p>/mockups/<slug>/mockup.html` (or `<version>.html`) and registers it so you can edit
  the HTML free-form.
- **`ostler milestone register|unregister <m> <ref>...`** updates `materials:` frontmatter and the
  `## Registered Material` link table in `milestone.md`. **`ostler milestone grill|decision <m> <topic>`**
  writes `grills/<topic>.md` / `decisions/<topic>.md` from stdin.
- **`ostler story edit <story-id> [--title ...] [--delivers ...] [--status ...]`** updates a
  story's frontmatter and/or body from stdin.
- **`ostler gc [--dry-run]`** promotes any `manuals/<slug>/manual.md`, `features/<slug-path>/page.md`,
  or `mockups/<slug>/mockup.html` whose `expires_when_done` story or epic is done into `replaced_by`
  and removes the old sibling (or deletes the expired file when `replaced_by` is omitted). Also
  runs automatically when `workhorse-coder` closes a story.
- **`ostler layout check [--product <slug>] [--path <rel>] [--tracked-only] [--json]`** audits the
  artifacts folder for stray or non-canonical files (unknown top-level folders, flat manuals,
  flat mockups, flat feature pages without `page.md`, retired `milestones/*/target/`, stray
  milestone files) and exits non-zero when any are found.
- **`ostler milestone check-docs <name>`** crawls Markdown and HTML links from `milestone.md` (or
  `--root <system.md>`), verifying every registered material is reachable and every feature has
  >=1 manual, >=1 product page, `## Shape`, and a public interface (`## Contract`).
- **`ostler milestone check-split <name>`** mechanically verifies **100% claiming** across stories'
  `delivers:` for every material registered in `milestone.md` (`manuals/<slug>/manual#U<n> steps ...`,
  `features/<area>/<page>#<section>`, `mockups/<slug>/mockup#<unit>`,
  `systems/<system>/<page>#<ContractItem>`), zero step collisions, and valid contiguous step-prefix
  dependencies. (Legacy `M/target/` milestones remain supported for backward compatibility.)

## `epic.md` — single source of truth for an epic

```markdown
---
type: epic
id: pred-15
title: Account Credits "Aperçu" Billing Body at Legacy Parity
status: in-progress        # optional: planned | in-progress | done
followups: true            # optional: a backlog of filed follow-ups that no milestone owns
---

Free narrative prose (any headings: ## Goal, ## Method, ## Acceptance, …).

## Seeds

### apercu-landing-body
- status: researched       # backlog | researched | covered | resolved | dropped | deferred
- surface: account-billing/apercu-billing-body
- legacySurface: /{_locale}/employe/profile/edit (BuyCreditsAction)
- backing: GET /billing/customer → CustomerDetails

The first paragraph after the metadata bullets is the seed summary; further prose is free markdown.

## Stories

### 01-apercu-billing-body
- title: Account Credits "Aperçu" Billing Body at Legacy Parity
- id: pred-16
- covers: apercu-landing-body, apercu-subscription-change-plan-link
- phase: 1
- effort: 8-10 hours
```

- `## Seeds` → `### <seed-id>` per seed (omit the whole section for a seedless epic).
- `## Stories` → `### <slug>` per story, carrying the coverage edge `covers:` (seed ids). A
  story's blockers are *not* here: its own `story.md` carries a `## Dependencies` section listing
  one `- Blocked by: <sibling-slug>` per blocker, or the bare `(none)`.

## The two faces — pick one, then read its reference

Both faces drive the same functional core, and neither is a wrapper over the other.

- **[references/command-interface.md](references/command-interface.md)** — the CLI. Every
  command with its flags and JSON shape: `doctor`, `list`/`search`/`query`,
  `next-epic`/`next-story`, `path`, the `create`/`update`/`seed`/`backlog`/`milestone`
  mutators, `edit` repair, `vet`, the `ostler book` group, the `qa` control plane and its
  browser-diagnostics manifest, and `artifact`. Read it when you are writing a shell step,
  a gate, or a prompt that runs ostler from a terminal.
- **[references/stack.md](references/stack.md)** — the book's `stack.yml`: every key, the
  template values, and the copies and `ostler env` commands that run them. Read it when you
  are writing or repairing a stack file, or when a command needs the environment's variables.
- **[references/python-api.md](references/python-api.md)** — `from ostler import Ostler`,
  the CLI-to-method table, `ostler.path` for deriving a doc path without loading a graph,
  and the snapshot/caching semantics. Read it when you are writing a `workhorse` node,
  script, or test.

A third reference is neither face — it is the format ostler *executes*:

- **[references/qa-plan-authoring.md](references/qa-plan-authoring.md)** — a story's
  `qa_plan.py`: the `plan`/`target`/`background`/`secret`/`input_file` declarations, the `@scenario`
  decorator, everything a scenario reaches through `qa`, and the rules validation enforces. Read
  it when you are writing or repairing a QA plan.
- **[references/qa-harness-reference.md](references/qa-harness-reference.md)** — each `qa.*`
  call's arguments, return value and failure: `qa.http`, `qa.fixture`, `@node.key` and `$name`
  references, the address book behind `{name}` in a `base_url`, `qa.window()`,
  `qa.diagnostics` and `qa.tree`. Read it before a plan calls anything the authoring guide
  does not show.

**[scripts/check_staged_files.py](scripts/check_staged_files.py)** is the commit check half of
that format: a run writes traces, videos and a ledger under `<spec>/qa/`, and this refuses to
commit them — any staged blob over 1.5 MB, and anything staged from a directory a run wrote.
The repo that motivated it had committed 2,167 such files and 297 MB before anyone noticed. An
exception is a path glob in `[check-staged-files] allow` of `.agent-checks.toml`, tracked so a
reviewer sees it; `farrier checks all` runs the check, and farrier installs the `.gitignore` line.

**Short handles.** An id is `<PREFIX>-<26-char ULID>`; ostler abbreviates it git-style to the
shortest unambiguous `<PREFIX>-<6+ chars>`. Human output prints handles, `--json` prints full
ids, and a handle is accepted wherever a command takes an id. Never write a handle into a
document — it lengthens as soon as a colliding id is minted.

## Planning graph checks

```
story (epic.md ## Stories)  ->  covers: seed (epic.md ## Seeds)
```

`ostler doctor` checks the planning graph (every Concept has a non-empty `type`) plus the typed
referential-integrity contract:

- **cross-epic references** — an id/slug used inside epic E that only resolves in another epic
- **orphan seeds** — an active seed no story covers
- **dangling references** — a seed id or sibling slug that resolves to nothing

It exits non-zero when any error-level finding is present (safe to gate a workflow node on).
Warning-level findings (`story-covers-no-seed`, `ungrounded-surface`) are reported but don't fail
the check.

**The service book.** A service's behaviour lives in the book under `services/<repo>/<name>/` in the artifacts folder, or `services/<name>/` in a repository that keeps its book, written
with [references/book.md](references/book.md) and read with `ostler search`, `ostler book explain` and `ostler book decisions`.
`ostler search` ranks one full-text index of the service books, the manuals, the system pages, the
company, team and product pages, the artifacts `docs/` folder and the planning records. Each use case
of a manual is a hit of its own, of kind `use-case`. A term may be a label in any of the book's
languages, a source file or a part of its path, or several words in any order. A hit holding every
word ranks above one holding a few. A hit on a manual or system page says whether the app does it
today or which story will deliver it. `ostler system-design gaps <milestone>` lists every such place.

Say what you are looking for in three to six words, quoted, and name the kind when you know it:
`ostler search 'edit project name' --kind endpoint`. One bare word matches too many entries, and the
one you want lands below the ten hits a search prints. Small words such as `the` or `how` are left out. A search that prints ten hits has more below them, so add a word or
a `--kind` before you conclude the book says nothing.

A machine that holds the `vectors` extra of ostler and its model also ranks by meaning, so a phrase or
a whole question finds an entry that shares none of its words. Nothing changes in how you type a
search. `ostler index embed` makes the vectors once. After that a search embeds the few entries that
changed. Run it again when a search says on standard error that entries have no vector. A machine without
the extra or the model searches by words, as before, and says nothing about it.
`ostler index fetch-model` prints the model, its size and where it comes from, and downloads nothing.
It downloads only with `--yes`. That yes belongs to the person whose machine it is, so ask before you
pass it.

`--kind question` finds an open question, `--service` keeps one
book's elements, and `--root books,pages,docs` names the roots to read. Without `--root` it reads
every root but epics, milestones, specs and the register. `ostler book search` is the same search over
`books,pages`.

Read what a search says of itself before you act on it:

- `status:` under a use case says whether the app keeps it: a test plays every step, a milestone still
  has to build a step, the app lacks something, or no test plays it. It is read from the scenario.
- "no page holds every word of the question" on standard error means the hits are only the nearest pages.
- "nothing found" and exit code 0 mean that no page says it. Try another word once, then treat the
  behaviour as undecided.
- "could not search" and exit code 2 mean that the search broke. It says nothing about the product.

A word the pages never use is taught to the project in its `agents.yml`. Each group holds words that
mean the same, and `book.pages` names pages of the repository that state behaviour, such as its design
system:

```yaml
book:
  pages: [docs/design-system.md]
  same_words:
    - [customer, client]
    - [sign out, log out]
```

`ostler index check` lists each page that says how the product behaves and that no search reads.
`ostler index ask <file>` asks each question of a TOML file and lists those whose answer is not in the
first three hits. A question names what it `finds`, or an empty list when no page answers it. Add a
question there each time a search misses.

## Id allocation, profiles, templates

- `create epic|story` allocates an id,
  scaffolds the markdown, and (for stories) inserts the `### <slug>` block into the epic's
  `## Stories`. There is no external id allocator.
  The prefix is `repo.id_prefix` in the `agents.yml` at the graph root; a mint refuses while it is unset.
- An id is `<PREFIX>-<ULID>`: the repo prefix plus 26 Crockford-Base32 chars (ms timestamp + 80 bits
  of randomness). It sorts by mint time and needs no coordination, so parallel worktrees can't
  collide. Older `<prefix>-<n>` counter ids keep resolving — an id is an opaque string.
- Profile is inferred from the tree: `full` when `docs/epics` exists (the epic/story/seed
  coverage graph), `exploration` otherwise (docs only, no coverage graph). Override via an
  `organization:` block in `agents.yml` (the legacy `ostler.yml` name still loads).
- For a documentation shape outside epic/story/spec, declare custom Concept kinds
  in `.agents/templates.yml` (`ostler template new/edit/find/delete/apply`), then operate on
  instances with the generic `ostler new/find/set/remove <kind> <name>` verbs.

## When to reach for it

- Any workflow node that needs "what's the next thing to work on" → `okf.milestone_epics()`,
  `next-epic`/`next-story`, not a hand-maintained queue file.
- Any node that needs to resolve a story id to a filesystem path (spec dir, story.md, branch name) →
  `ostler path`, not string-concatenation in a script.
- Any gate that checks graph health before letting a workflow proceed (e.g. author's
  `reconcile-artifacts.py`/`check-story-grounding.py`/an `ostler doctor` check) → shell out to
  `ostler doctor`/`ostler query` and branch on exit code or `--json` output, never re-implement
  referential-integrity checks by hand.
- Any resolver prompt that fixes a graph problem (dangling references, orphan seed, cross-epic
  contamination) → `ostler edit relink/rename`, `ostler seed`, or `set-status`, never a raw edit of
  `epic.md`'s generated sections.


## Service books and audits

For executable three-layer service books under `services/<repo>/<name>/` or `services/<name>/`, read [references/book.md](references/book.md).
To audit a service book against its app code, read [references/book-audit.md](references/book-audit.md).

Staged-file commit check script: [scripts/check_staged_files.py](scripts/check_staged_files.py).

### Book references and examples

- [chains.md](references/chains.md)
- [commands.md](references/commands.md)
- [example-agent.md](references/example-agent.md)
- [example-board.md](references/example-board.md)
- [example-command.md](references/example-command.md)
- [example-desktop.md](references/example-desktop.md)
- [example-game.md](references/example-game.md)
- [example-library.md](references/example-library.md)
- [example-live.md](references/example-live.md)
- [example-match.md](references/example-match.md)
- [example-page.md](references/example-page.md)
- [example-phone.md](references/example-phone.md)
- [example-servers.md](references/example-servers.md)
- [example-situations.md](references/example-situations.md)
- [example-storage.md](references/example-storage.md)
- [example-worker.md](references/example-worker.md)
- [filing.md](references/filing.md)
- [folder.md](references/folder.md)
- [formula.md](references/formula.md)
- [older-form/book.md](references/older-form/book.md)
- [older-form/commands.md](references/older-form/commands.md)
- [older-form/example.md](references/older-form/example.md)
- [older-form/words.md](references/older-form/words.md)
- [reading.md](references/reading.md)
- [sharing.md](references/sharing.md)
- [surroundings.md](references/surroundings.md)
- [three-layers.md](references/three-layers.md)
- [words.md](references/words.md)


## Cross-service system views

For architecture diagrams, call/event flows, handbooks, and feature trees across service books, read [references/system-views.md](references/system-views.md), [references/feature-tree.md](references/feature-tree.md), and [scripts/feature_tree.py](scripts/feature_tree.py).
