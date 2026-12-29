# Ostler command interface

The CLI half of [SKILL.md](../SKILL.md) — every command, its flags, and the JSON each returns.
Reached when you are writing a shell step, a gate, or a prompt that drives ostler from the
command line. A `workhorse` workflow script does **not** come here: it commands the graph
in-process through [python-api.md](python-api.md).

All read commands accept `--json`. Mutating commands allocate ids as needed and write canonical
markdown in place.

**Global**: `ostler --version`, `ostler -C/--chdir DIR <command> …`, `ostler --handles|--full-ids …`

**Short handles.** An id is `<PREFIX>-<26-char ULID>`; ostler abbreviates it git-style to
`<PREFIX>-<6+ chars>` — the shortest slice unambiguous in this repo. Human output prints handles by
default, `--json` prints full ids (a program wants the identity that never changes); `--handles` /
`--full-ids` override either. A handle is accepted **wherever a command takes an id**, in either
mode — `query`, `create story --covers`, `seed add/remove`, `backlog prune` — so a token copied out of one command goes into the next. Never write a handle
into a document: it lengthens as soon as a colliding id is minted. From Python, `okf.handle(id)` /
`okf.handles()` render and `okf.expand(token)` resolves.

**Inspect**
```bash
ostler doctor [--epic SLUG] [--json] [--no-schema]   # checks epics, stories, milestones, the register and decisions; non-zero on a break
```

**Retrieve**
```bash
ostler list   --type epic|story|spec|seed [--epic E] [--status S] [--json]
ostler search <query> [--type T] [--kind K] [--service M] [--root R] [--json]   # one ranked index: books, pages, manuals, systems, docs and records
ostler mcp                                           # stdio MCP server exposing read-only search (books, pages, manuals, systems, docs, milestones)
ostler index check                                   # pages that state behaviour and that no search reads
ostler index ask <questions.toml> [--top N]          # questions whose answer is not in the first hits
ostler query  stories-covering-seed <arg> [--json]
ostler next-epic [--json]                            # first epic in milestone order with unfinished work
ostler next-story <epic> [--json]                    # next runnable story (deps satisfied, not done)
ostler path epic <epic> | spec <story-id> | story <story-id> | branch <story-id> | branch <epic-id> --epic   # story/<story id> or epic/<epic id>
```

Epic and story folders are named by their ids: `create epic checkout-flow` writes
`<artifacts dir>/epics/<epic-id>/epic.md` with `slug: checkout-flow`, and `create story` writes
`stories/<story-id>/story.md`. Ask `path epic` instead of joining a path. Every epic command takes
the id, the handle or the slug, and `path branch` names the branch by the id it carries (`story/S-12`, `epic/E-3`).
A shelf still in the numbered `NNNN-slug` layout refuses every command until `ostler layout apply`.
A story is addressed by its id. The slug names the story's folder and its `### <slug>` heading in
`epic.md`. A slug passed where a story id belongs is refused, and the error names the id to use.

**Mutate** (allocates ids, writes markdown)
```bash
ostler create epic      <name>  --title T [--json]
ostler create milestone <slug>  --title T [--target] [--technical] [--source-items a,b] [--json]
ostler create story     <epic> <slug> --title T [--covers a,b] [--depends a,b] [--json]
ostler update story     <story-id> --title T --covers a,b --depends a,b
ostler delete epic <name> | story <story-id>

ostler milestone epics            <name> [<epic> ...]                  # set coding order and rewrite ## Epics
ostler milestone set-source-items <name> <id> ...                      # bind debt register ids to a technical milestone
ostler milestone check-split      <name> [--final] [--json]            # prove 100% lossless story coverage of M/target/ (manuals, features, mockups, systems)
ostler milestone impact           <name> (--changed <unit>... | --run-branch <branch>) [--json] # classify DONE/PENDING stories for mid-milestone amendments
ostler milestone bind-product     [--json]                             # write services/<repo>/product.yml from agents.yml book.product

ostler seed add    <epic> <id> [--status S] [--summary …] [--surface …] \
                               [--legacy-surface …] [--backing …] [--prerequisites …]
ostler seed remove <epic> <id>
ostler set-status  <story-id> <status>
ostler conflict    <story-id> <text> | ostler conflict <story-id> --clear

ostler backlog add <summary> --repo R --area A [--pattern P] [--symbol S ...] [--id ID] [--body T] [--json]
ostler backlog adopt --repo R <file> [--json]
ostler backlog prune <id> [--as done|dropped|promoted] [--reason T] [--json]   # closes a record; --as defaults to done, the other two need --reason
ostler backlog list [--repo R] [--status S] [--json]
```

`create milestone --target` scaffolds `target/{manuals,features,mockups,systems}/` beside
`milestone.md` and writes `services/<repo>/product.yml` (`product: <product>`) from the current
repo's `agents.yml`. Stories declare `delivers:` entries in frontmatter targeting
`target/manuals/<flow>#U<n> steps a-b` (or `#U<n>` for full case / `[REMOVE]`),
`target/features/<area>/<page>#<section>`, `target/mockups/<screen>#<unit>` (or `#layout`), and
`target/systems/<area>/<page>#<section>` (non-user-facing backend, AI/ML, and algorithmic
architecture specs promoted into `services/<repo>/systems/` as stories land; `## Production
Readiness` and `## Pointers` are skipped). `ostler doctor`, `ostler milestone check-split <name>`
(with `--final` checking promoted parity in `products/<product>/` and `services/<repo>/systems/`),
and `ostler milestone impact <name>` validate and track all four pillars.

`--depends` names sibling slugs inside the same epic, and lands in the story's own
`story.md` under `## Dependencies` — one `- Blocked by: <slug>` per blocker, or the bare
`(none)` when nothing blocks it. `epic.md` carries no dependency edge. `update story`
rewrites that section wholesale, so pass every blocker each time, or `(none)` to clear it.
`create … --json` returns `{"ok": true, "id": "<allocated-id>", "name": "<name-on-disk>", "message": "…"}`
— for `create epic`, `name` is the numbered directory it wrote; read it back rather than guessing the number.

**Repair / approve**
```bash
ostler edit relink    <old-path> <new-path> [--write]
ostler edit rename    <old-slug> <new-slug> [--write]
ostler edit settle-review <story-id> [--write]
```

**The service book** (written with [book.md](book.md))
```bash
ostler book search <term> [--service services.<name>] [--kind K]   # ostler search --root books,pages; names a flat book's move
ostler book explain services.<name> <Name>        # one item: its file, what it uses, what uses it, its decisions
ostler book decisions services.<name> [--story ID]   # services.<name> is services.<repo>.<name> in the artifacts folder
ostler book pages [--level company|team|product] [--check]   # the pages of the company, team and product books: level, slug, date, status, statement
ostler book pages --stamp SLUG                        # keep what each element a view pins says now, in SLUG.pins beside the page
ostler book pages --stale                             # each view whose pinned elements say something else since its stamp; exits 1 if any
ostler book move [NAME ...] [--repo REPO] [--from FOLDER] [--to FOLDER] [--dry-run]   # move flat books into services/<repo>/ and rewrite their module names
ostler book check services.<name> --app <code repo root>   # what the book leaves unsaid, and each SOURCES line whose code moved
ostler book missing services.<name> --app <root>  # source files no SOURCES line names, reaches or leaves out
ostler book stale services.<name> --app <root>    # files of the book whose code moved; `stamp` marks them read
ostler book affected services.<name> --app <root> --since <commit>   # the entries a change asks to play
ostler book run services.<name>                   # play the book against the running app
```

**Visual-fidelity check** (used by `coder`'s QA gates — see [[coder-workflow]])
```bash
ostler vet <screenshot> --manifest M (--cdp-url U | --regions FILE) --story ID [--state s] [--iou-threshold 0.5] [--json]
```

**QA execution control plane**
```bash
ostler qa validate DIR/qa_plan.py --spec DIR --json
ostler qa run DIR/qa_plan.py --spec DIR --json
```

Plan validation reports `passed|invalid`. Execution reports `passed|failed|blocked|invalid` and
owns deletion and recreation of `qa/`, service/driver cleanup, `qa-run.ndjson`,
`run-manifest.json`, and evidence. `qa_plan.py` and static `qa-inputs/` remain outside
disposable `qa/`.

A browser scenario also leaves `qa/traces/<scenario>-diagnostics.json` (manifest kind
`browser-diagnostics`) — the whole console and the whole network for that scenario, at the
fidelity the DevTools panels show, every record stamped with `atMs`, the run-relative offset
`qa-run.ndjson` also carries, so the two read against each other:

| Key | Holds | Why it exists separately |
| --- | --- | --- |
| `schema` | `"browser-diagnostics/3"` | a trace left by an older driver has a different shape (`/1` carried no headers or bodies, `/2` no `initiator`); without this the mismatch is only a jq crash, and the plan gets repaired toward the stale shape |
| `console` / `consoleCount` | every message, with `type`, `text`, `url:line:col` and `args` | the `warn`-level hydration or key warning that explains a failure is not an error; `args` holds the arguments as values, where `text` holds only DevTools' `{…}` rendering of them |
| `consoleErrors` | error-level text only | legacy, predates `console`; kept because plans assert on it — prefer `console` |
| `pageErrors` | uncaught exceptions (`name`, `message`, `stack`) | `pageerror` is a *different event* from the console; a throw during hydration is in no other key |
| `requests` / `requestCount` | every request issued, with `requestHeaders`, `requestBody`, and the response once one arrives | a request in here with no `status` and no failure was still in flight — a hung endpoint is in no other key |
| `responses` / `responseCount` | the same records that got a response: `status`, `responseHeaders`, `responseBodyBytes`, `responseBodySha256`, and `responseBody` or `bodyOmitted` | the only place a status or a payload appears; `[.responses[] \| select(.status >= 500)] \| length == 0` is how a 5xx is caught |
| `failedRequests` | requests that never completed, with `errorText` | `requestfailed` never fires for a completed 5xx; gate on `select(.errorText != "net::ERR_ABORTED")` or an app cancelling its own fetch goes red |
| `bodyBudgetBytes` / `bodyBudgetRemainingBytes` | the scenario's 8 MiB body budget and what was left | a scenario that stopped keeping bodies can tell that it did, instead of reading the gap as "no bodies were sent" |

A record that has no `responseBody` always has `bodyOmitted` saying why (`binary`, a
redirect, budget exhausted, never completed) — read it before asserting on absence, since an
uncaptured body and an empty one are the same empty string. Bodies over 256 KiB are kept to
that cap and flagged `responseBodyTruncated`, with the true size and sha256 still exact.
Declared secrets are replaced with `[REDACTED]` everywhere, and credential headers are masked
to `[REDACTED <n> chars]` with the header *name* kept, so authentication stays assertable.

`console`, `requests` and `responses` are capped at 50,000 records, the `*Count` key reports
the true total, and a `truncated` block names any list the cap actually bit. `pageErrors` and
`failedRequests` are uncapped. Full reference:
[QA-RUN.md](https://github.com/GabrielCpp/stablemate/blob/main/ostler/docs/QA-RUN.md).

**Schema-checked workflow artifacts** (a workflow's plan/review/qa docs under `<artifacts_dir>/epics/<epic id>/stories/<story id>/spec/`)
```bash
ostler artifact scaffold <kind> --spec DIR [--force]   # write the kind's skeleton into the spec dir
ostler artifact vet      <kind> --spec DIR [--json]    # validate the artifact against its contract
ostler artifact list     [--json]                      # show registered artifact kinds
```
