---
name: ostler-book
description: "Writing a service book in three layers that ostler checks and plays against the app: what goes in, what the core decides, what comes out, one item per file. Load when editing anything under services/<repo>/<name>/, writing a first book, moving an older book to this form, catching up with new commits, fixing a check or run finding, reading a book to build from it, or filing a decision or product page."
tags: [standards, docs]
---

# The service book

A service book says everything one app does, exactly enough that somebody who holds only the book can build the app again in any language, and nobody who uses it can tell the two apart. It is a Python package that `ostler` loads, checks and plays against the running app.

## The bar

A book is held to these at once. Fall back on them when no rule below covers the case.

- **True.** Every line is what the running app does, and a play can observe it.
- **Complete.** Every page, call, command, message and job of the app is an entry. What the book does not say does not happen.
- **Sufficient.** Two builders who never saw the app make the same one. Each text, limit, order, wait and failure is there.
- **Intelligible.** The Python says what. A file under `decisions/` says why.
- **Unambiguous.** A line has one reading. A sentence between triple quotes explains and decides nothing.
- **Of no technology.** A book names a language, a library, a table or a file of the app nowhere. It says what is kept and how a person meets it again.

A thing you cannot settle is written `asked("the question")`, or `assumed("why")` when you believe the answer. Both are printed as open. A guess written as a fact is a false book.

## The three layers

| Layer | Question | Folder |
|---|---|---|
| What goes in | Who starts it, with what, and what do they get back? | `entries/`, `shared/` |
| What is decided | Which end does it come to, and after which steps? | `core/`, `rules/` |
| What comes out | What is stored, sent, printed or read, and what if nothing answers? | `places/` |

`values/` holds the records and settings all three share, and `plays/` the states a play starts from. An entry runs a core, a core asks for moves, and a move reads or changes a place. Nothing points the other way.

```text
services/<repo>/
  stack/stack.yml                the parts a play starts
  stack/services/<name>.yml.j2   how one of them starts
  <name>/                        one app's book
    service.py                   imports each entry and lists it in one Service class
    entries/get_note.py          one page, call, command, message or job
    shared/every_call.py         one Around, answer or held value that entries share
    core/read_note.py            one decision, with the ends that are only its own
    rules/trimmed.py             one worked-out value, with its examples
    places/notes_table.py        one place, or one move on it
    values/note.py               one record or setting
    plays/two_notes.py           one World
    captures/  look/             samples and pictures the lines name
    decisions/<slug>.md          why something is so
    SOURCES                      which code of the app each file was read from
```

**One item per file, in a file that carries its name.** `ReadNote` stands in `core/read_note.py`. A small thing with one user stays with its user. [references/folder.md](references/folder.md) shows a whole folder and gives each rule of it.

```python
from ostler.words import *
from ..values.note import Note
from ..core.no_note import NoNote
from ..core.read_note import Found, ReadNote
from ..shared.by_id import by_id
from ..shared.no_note import no_note

class GetNote(Entry):
    on = call; address = "GET /notes/{id}"
    takes = by_id
    runs = ReadNote
    answers = {Found: Shows(call, status=200, body=Note), NoNote: no_note}
```

A field is one thing wherever it stands. The `Note.id` an answer gives is the `Note.id` another address takes, so the book deduces that the one can follow the other.

## What to read before writing

1. [references/reading.md](references/reading.md): the rules every line is read by, and the form of each way in. Read it whole.
2. The example met the same way as your app, from the list below. Copy its form.
3. [references/words.md](references/words.md): every word with its arguments. Search it for each word you write. A word that is not there is refused.

Then open a page when the app needs it:

- [references/three-layers.md](references/three-layers.md): a page that saves and shows the saved value again, and how each control's effects are worked out.
- [references/chains.md](references/chains.md): one call's answer handed to the next.
- [references/sharing.md](references/sharing.md): a sign-in, a feature flag, one error answer for many entries, a link to another company's page.
- [references/formula.md](references/formula.md): a number the app works out.
- [references/surroundings.md](references/surroundings.md): the stack a play runs on, and the stand-ins for other companies.

## The examples

- [Command](references/example-command.md): a script or tool in a terminal.
- [Agent](references/example-agent.md): a hook, a skill, a prompt or anything that asks a model.
- [Worker](references/example-worker.md): work a queue, a clock or a file starts.
- [Storage](references/example-storage.md): a server with a night job, stored files and long lists.
- [Library](references/example-library.md): functions other code calls, or a plugin.
- [Servers](references/example-servers.md): machines and cloud parts.
- [Page](references/example-page.md): a web page with files, a slow model and a paged list.
- [Phone](references/example-phone.md): permissions, no network, the background.
- [Desktop](references/example-desktop.md): windows, keys, shared files, other programs.
- [Live](references/example-live.md): an open line that pushes changes to a page.
- [Game](references/example-game.md): a picture drawn many times a second, packets, saves, mods.
- [Match](references/example-match.md): several players on one server.
- [Board](references/example-board.md): dragging, a draft saved by itself, another program driven by its screen.
- [Situations](references/example-situations.md): the form for a behaviour you know and whose word you do not.

## Which side is true

Settle this before judging any finding.

- **Building a story: the written intent is true.** Intent is the story, its review answers, the decisions and the product pages. Fix the side that contradicts it. A seat that may not edit the app keeps the intent in the book, leaves the play red and reports the finding.
- **Any other pass: the code is true.** A book written, moved or caught up says what the app does, bugs included. File a bug you meet as a decision with `status: defect`.

## Where a book lives

A book sits in the artifacts folder at `services/<repo>/<name>/`, imported as `services.<repo>.<name>`. Each part of that path is a Python name, so a hyphen becomes an underscore. The artifacts folder is `$STABLEMATE_ARTIFACTS_DIR`, else `artifacts_dir` in the stablemate config. A repository that keeps its books beside its code sets `book: {home: repo}` in `agents.yml`, and its books sit at `services/<name>/`.

One app that starts by itself is one book. `agents.yml` lists them under `book: {services: [api, web, worker]}`.

A book change in the artifacts repository rides a branch named like the code branch. `ostler book branch` opens it as a worktree and prints the book root. `ostler book land` lands it after the code lands.

## Data

A new app starts with every store empty, and only commands of the book fill it. A stored record that no command adds is refused. When the app has no such command, the book names one, and a story adds it to the app before the book can play. A play reads what was stored back through the app and never opens a store.

## What a value depends on

An address, a secret or a limit that differs between a developer's copy, staging and production is a `Setting`. The book says what it is for and which company's product answers there. It holds none of the values. Passwords, tokens, keys and people's addresses stay out of every file of the book.

## A call the app asks to send again

When an app refuses a call with a documented signal to retry, such as 409 for a stale version or 503 with `Retry-After`, that refusal is a Result of its own with its answer. A play never retries a call. File a decision that names the race and the signal, and play the entry three times before you commit.

## Work on a book

Run one `ostler book run` at a time. [references/commands.md](references/commands.md) gives the flags, the output and the exit codes of each command.

### Write a first book

1. List the app's behaviours from its code, area by area, as [[ostler-book-audit]] says. A fresh session makes each list. Done when every source file is in one.
2. Write the part every entry shares before any feature, and play it with one entry: the door, how a body, a query and a command line are read, headers, other methods, pages of other sites, the start, the settings, the log lines and the stop. When several helpers write the book, one of them owns this part. Done when `ostler book check <module>` asks nothing more of it.
3. List what starts the app: pages, calls, commands, messages, jobs, functions. Done when each one the code registers has a file under `entries/`, and `service.py` lists it.
4. Follow each entry down to what it stores, sends and prints, and write its core, places and values. Copy texts, limits and orders from the code. Take one entry at a time, or a few that share a core: read its code, write its files, check, then go on. A long session forgets what it only read. Done when `ostler book check <module>` prints nothing.
5. Give each file its line in `SOURCES`, one for each piece of code it says. Done when `ostler book missing <module> --app <root>` exits 0.
6. Play it, on a [stack](references/surroundings.md) that names the book. Done when every finding left is a page with no look.
7. Keep the look of its web pages with `ostler book look <module>`, and open some of the pictures. Done when `ostler book run <module>` exits 0.
8. Hand each area to a fresh reader with [[ostler-book-audit]], close each hole, and send a new reader until one finds none. Then run `ostler book stamp <module> --app <root> --audited`.

### Catch up with commits

1. `ostler book stale <module> --app <root>` lists each file of the book whose code moved, and each new source file no line reaches.
2. Read that code again and repair the file, or add the missing ones. Done when `check` prints nothing.
3. `ostler book affected <module> --app <root> --since <commit>` lists the entries to play. Run them with `--only`. When a page changed, take its look again.
4. `ostler book stamp <module> FILE... --app <root>` marks the lines you read. Done when `stale` exits 0. Until then `check --app` keeps listing each file you edited, so read its other lines first.

### Carry a story

Write the new behaviour in the book and its why under `decisions/`, in the same change as the code. Done when `check --app` prints nothing and `run` is green on the story's code. A story that changes a page takes its look again with `ostler book look <module> --only <Page>`.

A story never moves a book. When its book is in an older form, write the change in that form, from [references/older-form/book.md](references/older-form/book.md) with its [words](references/older-form/words.md), [example](references/older-form/example.md) and [commands](references/older-form/commands.md).

### Move an older book

A book whose `service.py` has no `from ostler.words import *` is in an older form. It has fewer facts than this one asks for: no layout, no order, no word for a silent partner. Treat it as notes. Write the first book as above, take names, decisions and rules from the older one, and read the code for the rest. Each decision keeps its file, and its `elements:` line gets the new names. Swap the folders when the new book passes its check, and delete the older one in the same commit.

## Decisions, questions, and the four books

A decision lives at `decisions/<slug>.md` with the header lines `story:`, `date:`, `elements:` and `status:`, a blank line, then the path taken, the one rejected, and why. `elements:` names items of the book.

A product page opens with `date:`, `sources:` and `status:` in the same way.

Four books hold rules, in this order of authority: **company** (`<artifacts>/company/<slug>.md`, written by people), **team** (`<artifacts>/teams/<team>/<slug>.md`, people), **product** (`<artifacts>/products/<product>/...`, agents), and **service** (agents), then stories. Report a conflict between two levels and settle neither side. Read [references/filing.md](references/filing.md) before filing a decision or a page.
