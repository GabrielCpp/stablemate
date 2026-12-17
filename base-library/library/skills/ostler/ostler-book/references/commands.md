# The commands on a book in the new form

Every command takes the book's module, as `services.event-viewer.viewer`, and runs from the
code repository. `--app` is the root of the code checkout. A command that cannot read the book
prints `error: <what to change>` and exits 2.

## Contents

- [check](#check)
- [cases](#cases)
- [run](#run)
- [missing](#missing)
- [stale and stamp](#stale-and-stamp)
- [affected](#affected)
- [explain and search](#explain-and-search)
- [up and down](#up-and-down)
- [branch and land](#branch-and-land)
- [What the new form does not have yet](#what-the-new-form-does-not-have-yet)

## check

`ostler book check <module> [--app <root>]` reads the book without starting anything. It prints
`<n> elements, <m> broken` and one line per broken element. It exits 0 when nothing is broken.
With `--app` it also follows every `source` and `code` pointer into the code, and notes each
source file no element reaches. [words.md](words.md) lists what it refuses.

## cases

`ostler book cases [<module>] [--changed NAME]... [--since COMMIT --app <root>]` prints, for each
surface element, a table of its cases, "(N cases from M combinations)", with the values of each
declaration and what comes out. Two sections follow:

- "how each state gets there": for each condition a state permits, the step that brings it
  about, "where it starts", or "described, not tested directly: no entry point brings it about".
- "where each id comes from": which step makes each id a request takes.

With no module it prints every book of the repository. `--changed` takes a `path::symbol`, an
element or a flag, and prints only the cases it touches. It exits 1 when a change reaches no
declaration, and names it.

## run

`ostler book run <module> [--only NAME]... [--journey NAME] [--fresh-data]` starts the stack when
it is not up, plays every journey and promise, then every case of every surface element, and
stops a stack it started.

- `--only` takes element names, repeatable or comma separated. `--journey` takes a journey or a
  promise by name.
- `--fresh-data` takes a running stack down with its data and starts it again first.
- A vendor's book is refused: it is played through the books that call it.

The report starts `<module> on local: <n> findings`, then a count per kind: journeys, boxes,
promises, rules, limits, screens, resources, dependencies, and `unseen`. A line per surface says
`<Element>: <k> of <n> outcomes to test came out`, with each outcome not seen. Each finding
follows as its kind (`Wrong`, `Missing`, `Gone`, `Unplayed`), the element, the book's claim,
what the service did, and the source. It exits 0 with no finding and 1 with any.

A play runs locally in containers. Never start a second `run` while one is live.

## missing

`ostler book missing <module> --app <root> [--under FOLDER]...` prints two sections:

- "## Files no element names": each tracked file of the service no `source` or `code` reaches.
- "## Left out by the book": each pattern of `Service(ignore=...)` with the files it covers.

`--under` answers for another folder of the app. It exits 1 when a file is unnamed.

## stale and stamp

`ostler book stamp <module> [ELEMENT...] --app <root> [--audited]` writes `STAMPS`: one line per
pointer, with the element, a digest of the code it points at, the commit, and the pointer.
`--audited` stamps every element. Naming elements stamps those and keeps the others' lines.
It prints `<module>: <n> stamped, <m> never read`. Never edit `STAMPS` by hand.

`ostler book stale <module> --app <root>` compares each pointer with its stamp.

- `<module> is current` and exit 0 when nothing changed.
- "## Stale elements" and "## Changed files no element names", and exit 1, when code changed.
- Exit 2 when the book has no `STAMPS` yet.
- A vendor's book prints that it has no code to compare, and exits 0.

`verified` answers as `stale` and writes nothing.

## affected

`ostler book affected <module> --app <root> --since <commit> [--out FOLDER]` reads the code that
changed since the commit. It prints the cases of each surface the change reaches, then
`journeys to play: <names>` and the path of `<service>-affected.json`. Both `--app` and
`--since` are required. Give `--out` a folder outside the checkout, because without it the file
goes to the current folder.

## explain and search

`ostler book explain <module> <Element>` prints what every book says of one element: where it is
kept, what it permits, who reads it and writes it across books, and each decision that names it
with its text.

`ostler book search <term> [--service <module>] [--kind KIND]` prints each element and decision
whose sentence or text holds the word, one line each, as `<module> <kind> <Name>: <sentence>`.
Read it before you open source files.

## up and down

`ostler book up [<repo>] [--fresh]` starts the repository's stack and keeps it running, so later
plays reuse it. `--fresh` takes it down with its data first. `ostler book down [<repo>]` stops it.

## branch and land

`ostler book branch` opens the book branch named like the current code branch, as a worktree of
the artifacts repository, and prints the book root. `ostler book land` lands it on the artifacts
base by rebase and fast-forward, then removes the worktree and the branch.

## What the new form does not have yet

These are refused on a book in the new form:

- `decisions` and `files`. Read decisions with `explain` and `search`.
- `--env` on `run`, `check` and `explain`, because a play is local only.
- `--since` and `--story` on `stale`, `--story` on `verified` and `affected`, and `--files`
  on `missing`.

These are not built yet:

- `ostler book migrate`, which would apply the numbered changes of the format to a book, is
  designed and not built.
- A `Screen` plays in a browser only. A desktop window, its `viewport` and its `announced`
  texts play in an old-form book alone, and a three-layer book of a desktop app waits for them.
- A play compares resources only with an AWS stand-in that a queue of `stack.yml` names. On
  another platform, such as Google Cloud, the report says the resources were not compared.
