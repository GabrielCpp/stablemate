# The `ostler` command reference

Every verb the CLI exposes, with its real flags. The
[README](https://github.com/GabrielCpp/stablemate/blob/main/ostler/README.md) covers what
ostler is, how to install it, and the shortest path to a first epic; this file is the
exhaustive listing you come back to for a flag.

Ostler operates relative to the **current working directory** — roots default to
`<cwd>/docs/{milestones,epics,specs}`. Every read command accepts `--json`; every
mutating command allocates ids as needed and writes canonical markdown in place.

The commands fall into two surfaces that barely overlap:

| Surface | Verbs | What it operates on |
|---|---|---|
| **The planning graph** | `doctor` `list` `search` `query` `next-*` `create` `delete` `seed` `set-status` `unblock` `backlog` `milestone` `edit` `path` `vet` | `products/<product>/milestones/`, and on the artifacts shelf `epics/` (each story's `spec/` beside its `story.md`) and `backlogs/` |
| **Verification** | `qa` `artifact` | a story's spec dir, and what a QA run produces |

## Global

```bash
ostler --version
ostler -C, --chdir DIR <command> …            # operate as if run from DIR
ostler --handles  <command> …                 # print ids as short handles
ostler --full-ids <command> …                 # print ids in full
```

An id is `<PREFIX>-<26-char ULID>`, which nobody retypes, so ostler abbreviates it git-style to a
**handle** — `<PREFIX>-<6+ chars>`, the shortest slice unambiguous among the ids in the repo.
Human-readable output prints handles by default and `--json` prints full ids: a person wants a
short token, a program wants the identity that never changes. The two flags override either
default.

Input is not modal. **A handle is accepted wherever a command takes an id** — `query`,
`create story --covers`, `seed add`/`seed remove`, `backlog prune` — no matter
how the run prints, so a token copied out of one command goes straight into the next. Anything that
is not a handle (a slug, a doc path) passes through untouched.

A handle **lengthens** when a colliding id is later minted. It is a display and input form only:
what gets written into a document is always the full id.

## Inspect

```bash
ostler doctor [--epic EPIC | --milestone NAME] [--path PATH]... [--json] [--no-schema]
#   conformance + referential integrity; non-zero on an error-level finding.
#   --path keeps the findings about one file or folder of the book, on the shelf too.
#   --no-schema skips JSON Schema validation.
ostler layout apply
#   rename every epic and story folder on the shelf to its id and record each epic's slug;
#   exit 1 names each folder it could not move.
```

`--path` takes an absolute path, or a path relative to the repo root, the way doctor prints the
files it reports. A path under no doc root is refused with the roots it accepts, the artifacts
shelf included. An `--epic` that names no epic is an `unknown-epic` error, and `next-story` with an
unknown epic exits 1, so a typo never reads as a clean result.

A failure inside ostler itself prints one line, `ostler <command>: internal error at <file>:<line>:
<type>: <message>`, and exits 70. `OSTLER_DEBUG=1` prints the stack instead.

## Retrieve

```bash
ostler list  --type ETYPE [--epic E] [--status S] [--json]
ostler search <query> [--type TYPE] [--kind KIND] [--service MODULE] [--root ROOT] [--limit N] [--match] [--json]
ostler mcp                                      # stdio MCP server exposing read-only business search (books, pages, milestones)
ostler index build [--json]
ostler index embed [--json]                   # embed the entries that have no vector yet
ostler index fetch-model [--yes]              # describe the model; download it only with --yes
ostler query stories-covering-seed <arg> [--json]
ostler next-epic [--json]                     # first epic in milestone order with unfinished work
ostler next-story <epic> [--json]             # next runnable story (deps satisfied, not done)
ostler path epic <epic> | path spec <story-id> | path story <story-id> | path branch <story-id|epic-id|milestone> [--epic]
ostler path milestone <slug> | path notes <slug> | path manual <slug> | path systems
```

`search` ranks rows with BM25 across one index: a row per markdown section of every document root,
of the company, team and product pages (`pages`) and of the artifacts `docs/` folder (`docs`), and a
row per element of every service book (`books`). Hits that hold every term come first, then hits
that hold some, with prefix and stemming matches. A word inside a CamelCase name, heading or slug
matches too, so `order` finds `RefundOrder`. `--root` takes one root or a comma list, such as
`books,pages`, and `--root all` reads every root. Without `--root` or `--type`, the search leaves out
epics, milestones, specs and the register. `--kind` keeps one book element kind, or `company`, `team`
or `product` for a page. `--service` keeps the elements of one book beside every other root. A book
is loaded only when the search reads `books`. `index build` builds or refreshes the store that backs
it and reports the counts.

`search` also ranks by meaning on a machine that holds three things: the `vectors` extra
(`pip install 'ostler[vectors]'`), the model, and the vectors of the entries. It then takes the first
50 rows of the word ranking and the first 50 of the ranking by meaning and merges them by reciprocal
rank, so a phrase or a question finds a row that shares none of its words. The printed score is 1.0
for a row that is first in both rankings. A `--match` query is ranked by words alone. A machine that
lacks any of the three prints the word ranking, unchanged, with no notice.

`index embed` makes the vectors. It embeds each row that has none and keeps the vector under the
SHA-256 of the row's names and the first 1,000 characters of its text, in
`<cache>/ostler-vectors/vectors.sqlite`. A corpus is embedded once, at about 0.17 seconds a row.
After that a pass embeds only the rows whose text changed, and a second checkout of the same text
embeds nothing. A search embeds its query and never a row. When rows a default search reads have no
vector, the search ranks them by their words and names `ostler index embed` on standard error. With
no runtime or no model, `index embed` exits 2 and standard error names what is missing.

`index fetch-model` prints the model (`BAAI/bge-small-en-v1.5` at a pinned revision, two files, about
133 MB), where it comes from and the Hugging Face cache folder it would be kept in. Without `--yes`
it downloads nothing and exits 2. With `--yes` it downloads those two files. No other command
downloads. The model runs on the CPU of the machine, and no text of a book or a page leaves it.

Epic directories are named by the epic's id (`<artifacts dir>/epics/<epic-id>/`), and a story's
folder by the story's id (`stories/<story-id>/`). Ask `path epic` rather than joining a path
yourself. Every command below takes the epic's id, its short handle or its slug.
`ostler layout apply` renames the folders of a shelf still in the numbered `NNNN-slug` layout.

A story is addressed by its id. The slug names the story's `### <slug>` heading in
`epic.md`, and no command looks a story up by it. A slug passed where an id belongs is refused, and
the error names the id to use.

`--type` accepts the planning types (`epic`, `story`, `milestone`, `spec`, `seed`) and any kind
a repo declared in its own template.

## Mutate

```bash
ostler create epic    <name> --title T [--json]
ostler create milestone <name> --title T [--source-items id,id] [--technical] [--json]
ostler create backlog-item <text> [--section S] [--json]
ostler create story   <epic> <slug> --title T [--covers a,b] [--depends a,b] [--json]
ostler create spec    <story-id> <doc> [--title T] [--json]   # idempotent; retro-stamps free-form docs
ostler update story   <story-id> --title T --covers a,b --depends a,b
ostler delete epic <name> | delete story <story-id>

ostler seed add <epic> <id> [--status S] [--summary …] [--surface …] \
                            [--legacy-surface …] [--backing …] [--prerequisites …]
ostler seed remove <epic> <id>
ostler set-status <story-id> <status>
ostler unblock <story-id> | unblock --epic <name> | unblock --all   [--status S] [--json]

ostler backlog adopt --repo R <file> [--json]
ostler backlog add <summary> --repo R --area A [--pattern P] | backlog prune <id> | backlog list [--json]
ostler milestone set-source-items <name> <id> [id ...]
ostler milestone epics <name> [<epic> ...]
```

`--depends` names sibling slugs inside the same epic, and lands in the story's own
`story.md` under `## Dependencies` — one `- Blocked by: <slug>` per blocker, or the bare
`(none)` when nothing blocks it. `epic.md` carries no dependency edge. `update story`
rewrites that section wholesale, so pass every blocker each time, or `(none)` to clear it.

`create … --json` returns `{"ok": true, "id": "<allocated-id>", "name": "<name-on-disk>",
"message": "…"}`. For `create epic` the `name` is the directory that was written, which is the
epic's id.

`unblock` clears the give-up stamps a coder run leaves behind — `QA give-up after N attempts …`,
`Docs blocked — needs manual review: …`, `Blocked` — and restores `Not started` (or `--status S`).
Newer coder runs no longer write those stamps — a give-up ends the run instead — but stories
stamped by older runs still carry them. It exists because
that stamp is a *sentence*, it lands in both the frontmatter and the body bullet of every
`story.md`, and one run stamps several stories at once. A story whose status is not in that
vocabulary is never rewritten, so a `QA passed` story survives `--all` and a second run is a
no-op that still exits 0. Note what it does *not* change: a blocked story was already eligible
for selection — `next-story` only skips *done* work — so unblocking is about the label the next
agent reads, not about selection. The per-run skip lists (`blocked-epics.txt`,
`qa-skip-stories.txt`) live in the workflow's run dir and are not ostler's to clear; a fresh run
drops them on its own.

`update story` replaces the title, seed coverage and sibling dependencies stored in the parent
`epic.md`. All three options are required so the command expresses one complete metadata state.
It preserves the story id, `story.md` bytes, status, optional metadata and subsection prose.
`delete epic` removes the epic directory and its references from every milestone.

`create backlog-item` is the normal entry point for new intake: it files one record on the
Register and persists a full id. `backlog add` does the same. `backlog adopt` turns an old bullet
list into records once and deletes the list. `backlog prune` closes a record as done, dropped or
promoted.

`create milestone` allocates an id independent of the readable `<name>`, writes the milestone to
`products/<product>/milestones/NNNN-<name>/` in the artifacts folder with the next free number for that product, and records full backlog ids in
`sourceItems`. The bare `<name>` still names the milestone in every command. `doctor` warns on a
milestone folder with no number and prints the `git mv` that numbers it.
`create milestone` takes the product from the code repository it starts in, so run it there (`ostler -C <repo>`). From the artifacts folder it refuses. A repository that still holds `docs/milestones/` is refused with the commands that move it.
`--technical` writes `kind: technical` and the sections of a milestone that removes debt and changes
nothing a person sees: Outcome, Release Boundary, Acceptance and Non-Goals. It has no areas and no
journeys. Several milestones of either kind can be `approved` at once.
`milestone set-source-items` replaces that ownership set on an existing milestone and accepts full
ids or unambiguous short handles. `doctor` reports an error if one backlog id is owned by more than
one milestone.

`milestone epics <name> <epic>...` sets the milestone's epics in coding order. It takes each epic
by id, folder or slug, stores the ids under `epics:`, and writes the `## Epics` section under the
milestone's title: one line per epic with its title and id. With no epic it resolves the
list the milestone already holds, which moves a list written by name onto ids. Once the milestone
is `approved`, `doctor` reports an epic listed by name and an `## Epics` section that is not the
list as errors.

`doctor --milestone <name>` checks one milestone, the epics it lists and their stories, and exits 1
on any error. Beyond the graph checks it refuses an epic or story with no `id:`, an epic folder with
no `epic.md`, an epic with stories whose `epic.md` lacks `## User Outcome`, `## User Journeys`,
`## Delivered Experience`, `## Guardrails`, `## Non-Goals`, `## Acceptance` or `## Method`, and a
story that covers no seed outside a follow-ups epic.

An epic can name request lines instead of seeds. Its `epic.md` frontmatter then holds `lines: [R1, R3]`, and
`doctor` asks for one filled `## Change` section in place of the seven above. A story names request lines
the same way, with `lines: [R1]` in its `story.md` frontmatter, and `doctor` then drops its seed requirement.

## Repair and approve

`edit` is **dry-run unless `--write`** — it prints the plan it would apply, which is what
makes a rename across a whole graph reviewable before it happens.

```bash
ostler edit relink        <old-path> <new-path> [--write]
ostler edit rename        <old-slug> <new-slug> [--write]
ostler edit settle-review <story-id> [--write]
#   flip a story's status from its review-resolution.json, gated on the artifacts
#   and assertions the verdict cites.
```

## Template-declared kinds

Once a repo declares its own hierarchy in `.agents/templates.yml`, the same four generic
verbs work against instances of any kind it declared:

```bash
ostler template new  <name> [kind ...] [--json]      # declare a template, optionally stubbing kinds
ostler template edit <name> --set <kind>.<field>[.<subfield>]=<value>
ostler template find [<name>] [--json]
ostler template delete <name>
ostler template apply  <name>                        # mkdir -p each doc_root + inject AGENTS.md guidance

ostler new    <kind> <name> [key=value ...] [--json]  # <parent-kind>=<name> scopes nesting
ostler find   <kind> [<name>] [--json]
ostler set    <kind> <name> key=value [key=value ...] [--json]
ostler remove <kind> <name> [--json]
```

The schema, a worked 3-level nesting example, and the bundle-vs-leaf shape rules are in
[SPEC.md §9](https://github.com/GabrielCpp/stablemate/blob/main/ostler/SPEC.md#9-templates-and-template-declared-kinds).

## Verification control plane

`ostler qa` owns the bookkeeping for a QA run: the plan, then the ledger of what actually
happened.

**Plans.** A plan declares command, Playwright and Maestro targets and maps every
scenario to the ids it covers:

```bash
ostler qa validate <qa_plan.py> [--spec SPEC] [--json]
ostler qa run      <qa_plan.py> [--spec SPEC] [--stop-on-fail] [--scenario ID] [--out-dir LABEL] [--json]
ostler qa clean    --spec DIR [--yes] [--json]
```

Validation rejects unsupported actions and locators, disposable pre-run
inputs, literal secrets, and coverage without a machine assertion. Each run starts with an
empty `qa/`, writes an append-only ledger and a content-hashed manifest, and returns
`passed`, `failed`, `blocked` or `invalid`. Browser and mobile targets record continuously
by default.

`--scenario` with `--out-dir` is the dry run an author uses while writing a plan. `--out-dir`
is a **label**, not a path: it always resolves to `<spec>/qa/<LABEL>/`, so a rehearsal lands
inside the one directory a repo ignores and cannot invent a tracked sibling. `qa clean`
removes generated QA output recursively and never `qa-inputs/`, which holds a plan's
tracked fixtures.

**Sessions.** The step-by-step form, for a run driven interactively rather than from a plan:

```bash
ostler qa start  <run_id> --story S --spec SPEC [--env KEY=VALUE] [--daemon NAME:ARGV]
ostler qa step   --id ID --label L --mechanism {live,fixture} --cmd CMD --spec SPEC \
                 [--timeout N] [--capture KEY=$.path] [--out PATH] [--allow-fail]
ostler qa assert --id ID --label L --spec SPEC \
                 --check {cloudwatch_filter,event_present,field_equal,http_status,no_duplicate} \
                 [KEY=VALUE ...]
ostler qa stop   --spec SPEC        # kill daemons, write the session_stop summary
ostler qa report --spec SPEC [--out-dir LABEL] [--ledger]   # render qa-report.md for a human
ostler qa frames --spec SPEC (--step ID | --at SECONDS [--target T]) [--around S] [--fps N] [--out-dir LABEL]
ostler qa replay --spec SPEC
```

`--daemon NAME:ARGV` starts a background process for the session; append `:READY_URL` to poll
before advancing. `ARGV` is a program and its arguments, split the way a shell would split
quotes but never handed to one — `&&`, `|` and `$VAR` reach the program as literal arguments
and fail at `exec`. A daemon is therefore a server, not a command line, and
`--daemon api:"go test ./..."` cannot be smuggled in as one. The full run contract is in
[docs/QA-RUN.md](https://github.com/GabrielCpp/stablemate/blob/main/ostler/docs/QA-RUN.md).

**Report.** Every `qa run` ends by rendering `<spec>/qa-report.md` from the ledger — one
section per covered id with its verdict, the step each covering
assertion ran in, observed and expected values, and the screenshots behind it, then every
scenario step by step and a list of warnings (assertions with no
observed value, aborted scenarios). `qa report` re-renders it; `--out-dir LABEL` renders a dry
run's to `qa/LABEL/report.md`; `--ledger` prints the flat listing instead. When the run
recorded its target, each step in the report says where it sits in the video
(`recording 0:14.9–0:16.8`, a link that seeks there) and carries the `qa frames` command
for it.

**Frames.** `qa frames` pulls the frames around a step out of the recording: `--step` takes
the step id the report shows (or a unique fragment of its label), `--at SECONDS` a position
instead (`--target` names which recording when several targets were recorded). One PNG per
`1/--fps` seconds (default 10) of the step widened by `--around` seconds either side
(default 1.0) lands in `<spec>/qa/frames/<step-id>/`, each named by its position in the
recording (`0015.474s.png`), with an `index.md` listing them in order and marking the ones
inside the step's own span. Needs ffmpeg, the same binary the recorder used.

## Artifacts

Workflow artifacts (a plan, a review resolution, a QA outcome) are schema-checked against a
registered contract rather than trusted:

```bash
ostler artifact list [--json]                       # the registered kinds
ostler artifact scaffold <kind> --spec SPEC [--force]   # write the kind's skeleton
ostler artifact vet      <kind> --spec SPEC [--json]    # validate against its contract
```

The contracts themselves are in
[docs/ARTIFACT-CONTRACTS.md](https://github.com/GabrielCpp/stablemate/blob/main/ostler/docs/ARTIFACT-CONTRACTS.md).

## Local environments

`ostler env` renders the services the books' `stack/stack.yml` files declare into one compose file per
copy, and drives docker compose against it. `TARGET` is a book or one `book:service`. With no
target, it is the book you stand in, or every book from the repo root. `--copy` defaults to
`$STABLEMATE_LEASE`, then to `shared`.

An up keeps every service the copy already holds. Naming a book replaces that book's services.
Naming one `book:service` adds or rebuilds that service alone and keeps the rest of its book.

```bash
ostler env check  [--json]
ostler env render [TARGET...] [--copy NAME] [--fixtures SET[,SET]] [--json]
ostler env up     [TARGET...] [--copy NAME] [--fixtures SET[,SET]] [--fresh] [--wait SECONDS] [--json]
ostler env down   [NAME | --copy NAME] [--keep-data] [--json]
ostler env ls     [--all] [--json]
ostler env prune  [--dry-run] [--json]
ostler env schema
ostler env address NAME [--copy NAME] [--json]
ostler env compose [--copy NAME] -- ARGS...
ostler env exec [--copy NAME] -- COMMAND...
```

`exec` runs a command under the secrets the stack root's `secrets:` names. `ls` prints each service with its `about`, its address and the copies that run it, and exits 1 when
the stack files have errors. `ls --all` lists every copy on this machine with its worktree, age, last use and an `orphaned` or `idle` mark. `prune` tears down the orphaned copies and stops the idle ones, and `--dry-run` only says which. `schema` prints a JSON Schema for `stack.yml`.

`--fresh` drops the copy's volumes before it comes up, so its fixtures load again. `--fixtures`
replaces each book's `default-fixtures`. `--keep-data` keeps the volumes and the rendered files,
and deletes only the rendered secrets, so a later `down` without it drops the rest.

A bring-up of any copy but `shared` records the process that holds it: the one the caller
names, else the one named by `$STABLEMATE_LEASE_HOLDER`, which a workflow sets for the commands its
run starts, else the `env up` process itself. Every bring-up, of `shared` too, tears down each
other copy on the machine whose holder no longer runs, and names each one it reclaimed. The
`shared` copy is never reclaimed. `down NAME` removes the copy a run leased by its run id, for a
run that was killed.

## System design

```bash
ostler system-design contract <page> [--skills <dir>]...
#   print what one system design page demands of its code, as JSON; exit 1 when a finding is left.
ostler system-design check <system page> [--skills <dir>]...
#   print each place where the system's code tree and its pages disagree, as JSON; exit 1 on any.
```

The contract reads the `Shape` section of the page, of the system page above it and of each
`index.md` between them. Each claim cites a skill and a section, as `` `skill` "section" ``.
`sections` holds one row per cited section, however many claims cite it: the skill, the heading
found, and the file and the line that hold it. Its `claims` list each claim that cites it, with
the roles the claim fills and the page that states it. A claim that only links another page, such
as `client of the factory [Pricer](pricer.md)`, takes the sections of the claim on that page whose
role names this page, and the claim carries the role.

`code.paths` holds where the page's code goes. No page states it. One cited skill ships
`scripts/design_placement.py`. The command sends the page's claims to that
script as JSON and prints the paths it answers. `code.roots` holds the folders that
`[design-guard]` in `.agent-checks.toml` maps to the system, and each path is read under one.

Skills are read from `.claude/skills` and `.agents/skills` of the repository, then of the home
directory. `--skills` replaces them. `findings` names each skill that is not installed, each
section no heading opens with, each role a linked page does not give, a page no skill places,
and a system no folder maps to.

The check reads every page of the system that holds a `Contract` section, and takes the paths
its contract places. A page with no contract has no code. `modules` holds one row per placed
module, with its page and whether a mapped folder holds it, as a file or as a package of that
name. `findings` names each contract finding with its page, each placed module no mapped folder
holds, and each source file or package that sits beside the placed modules. Test files and
folders with no source are not judged.

## Service books

`ostler book` verifies, explores, plays and links service books under `services/<repo>/<name>/`
(or `services/<name>/` with `book.home: repo`). Shared third-party vendor books live under
`services/third_party/<vendor>/` with `Documentation(sites=(...))` and no `app`, so cross-book
checks and impact queries run offline.

```bash
ostler book check    MODULE [--app DIR]
ostler book run      MODULE [--no-stack] [--only A,B] [--partial --journey TITLE] [--fresh-data] [--out DIR]
ostler book affected MODULE --app DIR [--since REV | --story ID] [--out DIR]
ostler book explain  MODULE NAME
ostler book system   MODULE [--json]
ostler book system   MODULE --check
ostler book system   MODULE --impact [ELEMENT ...] [--json]
ostler book system   MODULE --audit [--app DIR] [--json]
```

### Cross-book graph and QA impact

- `ostler book system MODULE` loads the product's books and every referenced third-party or
  cross-repo book (`book=`), resolving HTTP, gRPC (`RpcCall`), CLI (`Invoke`), mobile (`listens`),
  feature-flag (`Flag.book`), event, `Foreign`, `Passes`/`Reaches`, `Asked` and platform edges.
  `--json` keeps `routers`, `runtimes`, `resources`, `links` and `open`, and adds `edges`, `books`
  and `disconnected`.
- `ostler book system MODULE --check` exits 0 (`system check: ok`) only when every declared link
  resolves with a matching kind, every third-party book declares `Documentation`, every screen
  declares `sends` or `sends_none`, no ask stays unrouted, and every non-standalone product book
  connects to the product graph, and every service listed under `book.services` in `agents.yml` has
  a book. `ostler book check MODULE` enforces the same rules for `MODULE`.
- `ostler book system MODULE --impact [ELEMENT ...]` walks the graph cycle-safely in both
  directions and prints upstream impacted books (`elements`, `only`, `journeys`, shortest paths,
  runnable `ostler book run` commands) and downstream dependencies. When `MODULE` is a third-party
  book under `services.third_party.`, it reverse-discovers calling product books with no `--app`.
- `ostler book affected MODULE --app DIR` propagates changed elements through the same graph and
  records upstream consumer books under `dependent_books` in `<service>-affected.json`.

### Backfilling existing books

1. Open a book branch (`ostler book branch`) and run `ostler book system MODULE --audit --app DIR`.
2. Create any missing vendor books under `services/third_party/<vendor>/` (or `services/<repo>/<vendor>/`)
   with `Documentation(sites=(...))` and only the operations your code calls.
3. Add `sends = (request(...),)` or `sends_none = "<reason>"` on every screen and wire `calls`,
   `listens`, or `Router` until no open asks remain.
4. Register `HttpService`, `CliService`, and `Flag` (`from ostler.book.dependencies import Flag`) in
   `Service.dependencies` and declare `Request`, `RpcCall`, `Invoke` in `calls` and flags in `reads`.
5. Set `standalone = "<reason>"` on retired or isolated books, then verify
   `ostler book system MODULE --check` prints `system check: ok` (exit 0).
