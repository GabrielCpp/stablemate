# The commands on a service book

Every command accepts a book module such as `services.event_viewer.viewer`. `--app` points at the code checkout (or repeatable `repo=path`). When a command cannot load the book, it prints `error: ...` and exits 2.

## Contents

- [check](#check)
- [cases](#cases)
- [migrate](#migrate)
- [run](#run)
- [missing](#missing)
- [stale, verified, and stamp](#stale-verified-and-stamp)
- [affected](#affected)
- [explain, search, and pages](#explain-search-and-pages)
- [up and down](#up-and-down)
- [branch and land](#branch-and-land)

## check

`ostler book check [service] [--app APP] [--strict] [--before-build] [--env ENV]` validates the book without starting containers. It prints `<module>: <n> elements, <m> broken` and exits 0 when `m == 0`.

- With `--app`: verifies every `source`, `code`, and `Unseen.proven_in` pointer against the code checkout and notes tracked source files no element reaches.
- With `--before-build`: notes each pointer that names code nobody has built yet, and passes. A story's delta written before its code is checked this way. The check after the build leaves the flag out.
- With `--strict`: fails when any `app`-backed checkout is absent.

## cases

`ostler book cases [target] [--changed NAME]... [--since COMMIT] [--app APP] [--summary]` lists cases grouped by outcome, followed by how each state and id is arranged.

- `--summary`: prints only the per-service trust summary (`format`, `STAMPS` status, playable cases, `unseen(tested)`, `unseen(unproven)`, outages, and every collapsed cross-book `From(Op, collapse=...)` contract).
- Omitting `target` checks all services listed in `agents.yml` `book.services` and opens with the trust summary.
- `--changed` takes a `path::symbol`, element name, or flag and exits 1 if it reaches no declaration.

## migrate

`ostler book migrate [service] [--all] [--app APP] [--plan FILE]` assists migrating a book to the current format version (`format=1`).

- Without `--plan`: inspects the book(s) and prints the proposed moves and manual conversion items without modifying files.
- With `--plan FILE`: executes the reviewed migration plan.
- With `--all`: migrates every service book of the repository together. A repository folder no import can name, such as `services/acme-shop`, gets a `repository` line that moves it to `services/acme_shop` and rewrites the references under `services/`.

## run

`ostler book run <module> [--only NAME]... [--journey NAME] [--fresh-data]` starts the stack if needed, plays journeys, promises, and surface cases, and reports findings (`Wrong`, `Missing`, `Gone`, `Unplayed`, `Bug`). A `Bug` is a manual step the app breaks, and the line `app bugs: N of M findings` counts them. Exits 0 on zero findings and 1 on any finding. Exits 2 when the book is refused and 3 when the environment cannot be judged, such as a phone book with no device attached. `--only` with a screen or an interaction plays the journeys that go through it, and notes the ones no journey goes through. Run only one `run` at a time. Vendor books cannot be run alone.

## scenarios

`ostler book scenarios <module> [--write]` lists each use case of the system's manuals with the scenario that plays it. `--write` drafts one for each use case that has none. Exits 1 when a use case has no scenario or a scenario is broken, and also right after drafting, because a draft proves nothing yet. The books with a page answer for every use case of the repository. Any other book names the missing one and the book that owes it, and `check` prints it as a `note:`.

## missing

`ostler book missing <module> --app <root> [--under FOLDER]...` lists tracked source files not named by any `source` or `code` pointer, and files excluded by `Service.ignore`. It then lists each interaction no journey takes, and each control no interaction presses. An interaction a sibling book's journey takes, or an `Unseen` names, is left out. Exits 1 when any file is unnamed or any interaction is untaken. The controls never fail the command, because a control may do nothing worth a play. Read each one and decide.

## stale, verified, and stamp

- `ostler book stamp <module> [ELEMENT...] --app <root> [--audited]` writes `STAMPS` hashes. `--audited` stamps all elements; naming elements updates only those. Never edit `STAMPS` by hand.
- `ostler book stale <module> --app <root> [--since COMMIT] [--story ID]` reports elements whose stamped code changed and changed files no element names. Exits 0 when current, 1 when stale, 2 when `STAMPS` is missing.
- `ostler book verified <module> --app <root>` records the verified commit (on new-form books checks staleness without editing `STAMPS`).

## affected

`ostler book affected [service] --app <root> --since <commit> [--story ID] [--out DIR]` lists cases and journeys touched by changes since `<commit>` and writes `<service>-affected.json`.

A change of one call selects cases one call away from it, and journeys however many calls away they are. A change of an API so selects the scenarios of the page that reaches it through a gateway. Books of another repository are read when they name this one, and their file is `<repo>-<service>-affected.json`. A book that does not load prints `not read:` and the rest are still selected.

Code that several features of a book share is proved once. Its change selects the feature most of the change is about, or one element when it touches no feature of its own, and the report lists it under `proved_once` with a `proved once:` line. A change of a stored record, a state or its table still selects every reader.

## explain, search, and pages

- `ostler book explain <module> <Name>`: prints everything every sibling book and decision says about one element (or `Screen.part`).
- `ostler book search <term> [--service <module>] [--kind KIND]`: searches elements and decisions across books.
- `ostler book pages [--level company|team|product] [--check | --stale | --stamp SLUG]`: lists or verifies company, team, and product pages and system views.

## up, down, and address

`ostler env up [target] [--copy NAME] [--fresh]` starts and keeps a named local stack copy running so repeated `ostler book run --copy NAME` plays reuse it. `ostler env address <service> --copy NAME` prints where a service answers, and `ostler env down [--copy NAME]` stops the copy and clears its ephemeral secrets and data. `ostler book up` and `ostler book down` delegate to the same stack owner.

## branch and land

`ostler book branch [--branch NAME]` opens the matching book branch in the artifacts repository as a worktree and prints its path. `ostler book land [--branch NAME]` rebases and fast-forwards it onto the artifacts base and removes the worktree and branch.
