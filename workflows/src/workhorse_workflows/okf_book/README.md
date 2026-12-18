# okf_book

The `okf-book` workflow. It writes the Python book of one service under `services/<name>/`, or under `services/<repo>/<name>/` where the book lives in the artifacts folder and the code repository keeps no book of its own.

## Launch

Run it from the root of the repository whose book it writes:

```bash
workhorse-okf-book run python_book --run-id book-api-1 --profile claude --service api --kind "an HTTP API" --source-folder api
```

`python_book` writes a first book, and a bare `run` starts it too. `catch_up` updates the books that exist, and its section is below. The parameters of `python_book` are `service`, `kind` and `source_folder`. `kind` is free text that says how a caller reaches the service. Given a book in the old form, `python_book` upgrades it to the three layers, as [main/README.md](main/README.md) says. The book's `run` brings up the repository's stack from `stack/stack.yml`.

The owner writes lap after lap until three of the book's own commands exit 0, in this order: `check`, `run` and `missing`. `missing` lists the tracked files under `source_folder` that no element names through its `source` and no `Service(ignore=...)` pattern covers, so a book cannot stop while the app holds a file it does not answer for.

When the three pass, the run stamps each of the book's modules with `ostler book verified`, after `ostler book stamp --audited` for a first book, whose every claim the run just wrote from the code. `STAMPS` then holds the commit each claim was read at. `verified` records the app's HEAD as the commit the book was judged at. A refused stamp sends the owner another lap with what the command printed, under the same lap cap. The stamp file sits inside the book's package, so the commit of `services/<name>/` carries it, and a later `catch_up` finds the book verified instead of naming it a first book.

Each time it stamps, `python_book` also writes `services/<name>/FORMAT`, the commit of the `ostler-book` skill's source the book was written against. The commit of the book carries it. A book that exists when the run starts and is behind that commit gets the commits and their diff in the owner's prompt on every lap. The `format_history` parameter names the checkout that holds the skill's history. Empty, it is the checkout the workflow package runs from. A history that cannot be read waits on an operator gate, except at the stamp of a first book, which is on the current format by construction: that run writes no `FORMAT`, commits, and says in its outcome that the mark was not written and why.

`--profile` names the agent profile of the home config. `--dry-run` walks the graph with the agent turns stubbed.

Attend a run through groom, never through its launch log: follow it with the `groom` MCP `watch` and `await_update` tools, and answer an operator gate with `reply` (or `workhorse-okf-book control --run <run-dir> questions|answer --text …|resume`).

## Catch up

`catch_up` brings every book up to the app's HEAD after commits no story answered. Run it from the root of the repository that holds the books, like `python_book`:

```bash
workhorse-okf-book run catch_up --run-id catch-up-1 --profile claude --services api
```

`services` names the books to catch up. An empty list means the services `book.services` in `agents.yml` lists, in that order, and with no list there, every service book under the book root. A named service with no book is a first book.

The run reads `ostler book stale` for each module of each book and sorts the books:

- A book with nothing stale and a green `ostler book check` in each module is named current and skipped.
- A book with no verified commit is named a first book for `python_book` and not written.
- A book whose `service.py` is in the old form is named for `python_book`, which upgrades it, and is neither read nor written.
- A book whose stale report cannot be read, or whose check exits 3 where nothing is stale, waits on an operator gate with the command, its exit code and what it printed. The answer reads it again.
- A book with nothing stale and a red check, or a green check that prints a note the book's register of declined notes does not cover, is filed for the format. The check's findings, each naming the element and what to state, are the owner's work list, and so are its uncovered notes. A green book whose notes the register covers is current.
- Each other book is filed on the run's work list and worked one at a time. A resume skips the stale reads of the books already filed or settled, and takes first the book it stopped on.

What says a book is behind the book format is the tool's own check, which every user has: `ostler book check <module> --app <root>` exits non-zero and prints one finding per thing the format now asks for. The run reads it for each module of a book with nothing stale. A book whose stale report names something is filed as today, and its check runs at filing too: a red check or notes make it a book for the format as well, with the same work list and the same outcome lines.

The history of the `ostler-book` skill is optional context. When the workflow runs from a stablemate checkout, or `format_history` names one, and the history reads, the owner also gets the commits and their diff. The `FORMAT` file of the book's package holds the commit of the skill's source the book was last judged against, and a book with none gets a derived mark: the last commit to the skill's source before the book's own last commit. When there is no checkout or the history cannot be read, the run goes on without it, logs that the format history was not available, and writes no `FORMAT` file. It never waits on an operator gate for that.

A filed book gets an owner turn per lap. The turn receives the changed elements with their files, what changed in the code each one reaches, the changed files no element names, and the diff of those files between the book's verified commit and HEAD. It updates the book and names each element it added. It plays the changed and added elements with `run --only` before it replies, and repairs the book until the run reads 0 fail. A run that exits 3 is reported in `blocked`. Then the run plays the book's own commands in order: `check` and `run --only` with the elements the report named and the turn added. Then it stamps the book with `ostler book verified`, which refuses while a file or function changed since the verified commit is named by no element and no ignore pattern, or a pointer names a file that is gone. In a book that holds `STAMPS`, the owner stamps each listed element as read with `ostler book stamp <module> <Element>` after it read the change, and `verified` refuses while a claim on changed code is not stamped. A change that leaves the behaviour as it was moves the stamp and leaves the claims as they are. The run never asks for the whole book's `missing` list, since completing a book is the job of `python_book`. A red command or a refused stamp starts the next lap with what it printed, up to three laps. A book still red after the third lap waits on an operator gate, as `python_book` does, with the red command's output as the question. The answer resumes the same book: the owner takes one more lap and its prompt receives the answer. The cap applies again after that lap, so each further red command asks again. An owner turn that replies `blocked` waits on an operator gate the same way, and the answer reaches the owner's next turn on the same book. A book is never failed, and the run never marks a work-list row blocked. A book waiting on the operator is left uncommitted and unstamped.

The owner of a book filed for the format gets the check's findings in its prompt as its work list: it states what each finding asks from what the app's code shows, and never invents a statement to silence one. The check's notes are a second work list after the findings, because a note does not fail the check and is still work: the format asks for what it names. The run groups the notes by kind, the text after the element's name and its colon, cut at the next colon or at 60 characters. For each note the owner either states what it asks, from what the app's code shows, or declines it in `declined` with one line, `<Element>: <reason>` for an element, or `<kind>: <reason>` for a whole kind that is not about the format the book is moving onto. The run writes those lines into the book's register, `services/<name>/DECLINED.md`, one line per declined note, `- <element>: <kind>: <reason>`, and `- *: <kind>: <reason>` for a whole kind, and the commit of the batch carries the file. At filing, a note the register covers is not work: it is not listed to the owner, it is not counted as remaining, and the outcome lines count it as declined. After a passing check the run reads the notes again. A note the batch listed that is neither gone nor declined sends the book another lap on the same batch with the notes that remain, under the same lap cap, and at the cap the notes that remain wait on the operator gate. The owner states links even though the play then checks each landing, and never marks a screen `first` to silence a note when the app reaches it by a link. A book with the history available also gets the commits and says in `format`, one line per commit, what it applied.

The run never plays a whole book. A book filed for the format plays what the owner's edits select: `ostler book affected <module> --app <code root> --since <the app's HEAD> --out <run_dir>/book-plan/<module>` reads the working tree against HEAD, so its diff is the owner's uncommitted edits. The run plays the plan's `only` with `run --only` and each journey of `by_journey` with `run --partial --journey`, as two plays when both exist, and `--fresh-data` on the first play of a module. A plan with nothing selected plays nothing. A whole plan plays only its `only` and `by_journey`, and its reason is recorded as owed to a whole play. A whole play belongs to a scheduled `ostler book run <module>`, not to catch-up. A book that is current in the app is not stamped with `verified`. A book that moved onto the format has `FORMAT` written at the head of the skill's history after its gates pass, when that history was available.

A book whose commands pass and whose stamp lands has the app's HEAD recorded, and the agent files are rendered. The run then commits `services/<name>/` with the subject `docs(<name>): catch the <name> book up with the app`. A book filed only for the format is committed with `docs(<name>): move the <name> book onto the current book format`, and the subject drops the second name, then the rest, where the service's name is long. A batch after the first adds ` (batch N)` to its subject when that still fits in 72 characters, and the subject shortens its wording before it drops the number.

The run ends on one line per book: current, caught up with its laps, elements changed and elements added, a first book, or moved onto the format. A book moved onto the format gets one line per batch, then one line per kind of note, then what remains:

```
web: batch 1: 15 asked, 15 done, 0 outside, 1 lap, 14 min, played 6 calls and 2 journeys green, committed
web: batch 2: 15 asked, 13 done, 2 outside, 2 laps, 19 min, played 9 calls green, committed
web: nothing leads to it: 56 to 26 (4 declined)
web: 26 notes remain: run catch_up again, about 2 batches
```

A batch line gives the items listed, those gone or declined after it, the notes outside its list that went too, its laps, the owner's minutes, and the calls and journeys played with the play's exit. A kind line gives the count when the book was filed, the count left that the register does not cover, and how many the register covers. A line `web: owed to a scheduled whole play: <reason>` comes after them when a whole play is owed. The run logs each line as its own record, after every other record of its own, so they are the last lines the operator reads from it. The commit body of a batch carries its line and the per-kind lines. The records of each book sit under `<run_dir>/outcomes/`, and its batches under `<run_dir>/batches/`.

A book moved onto the format is worked in batches, so a run is a known amount of work. `batch_notes` (15) is how many notes one batch gives the owner and `batches` (1) is how many batches one run does per book. The first batch holds every blocking finding and the first notes, kind by kind in the order the check printed them, up to `batch_notes`. A later batch holds the next `batch_notes` notes, read from a new check. The owner's prompt lists only the batch and states its size. After the owner's reply the run checks, meets the commit checks, plays what the batch's edits select, stamps and commits the batch. A scenario that outlives its own time limit makes the play red, and the play itself has no limit. A red check or a red play sends the owner back on the same batch, under the lap cap. Then the next batch starts when notes remain and the run has done fewer than `batches` batches for the book, and otherwise the book is settled for the run as `moved, N notes remain`. A new run reads the check again and batches the notes the register does not cover, so nothing about batch numbers is stored in the book. The owner's minutes are the wall clock of its turns, the `minutes` the run's `metrics.jsonl` records for them.

For an operator, one run costs one batch of work per book, 15 notes by default. Run `catch_up` again to do the next batch, or set `batches` to do several in one run. The `notes remain` line says how many notes are left and about how many more batches they take. In a batch line, `outside` counts notes the owner fixed that the batch did not list, so a number above 0 means the owner worked past its list.
