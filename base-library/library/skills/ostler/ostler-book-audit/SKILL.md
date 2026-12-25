---
name: ostler-book-audit
description: "Audit a service book against its app: read the app's code file by file and name each behaviour the book leaves out, states wrongly, or leaves unsettled. Also list what an app does from its code alone. Load when asked to list the behaviours of an app, whether a book covers its app, when asked for a book's coverage gaps, or when a book's writer sends you to read the finished book."
tags: [docs]
---

# Audit a service book

Find every behaviour of the service that its book leaves out or states wrongly. The book's own
commands compare files and the lines that were written, so a behaviour nobody wrote leaves them
green. A file of the app with one line in `SOURCES` can hide ten behaviours.

The reader is a session that did not write the book. A writer reads their own gaps as filled. When
you wrote this book and can start a subagent, start one and send it here. Take nothing the book
says of its own coverage as proof.

The work has two parts, done by two sessions. The first lists the behaviours from the code alone.
The second settles each of them in the book. A list made with the book open repeats what the book
says, so whoever makes the list never opens the book.

## List the behaviours

You need the app's checkout, the area with its files, and the file to write the list to.

1. Read each source file of the area whole, one at a time. The app's tests and test doubles are no
   behaviour.
2. List what a user or a caller can do and see there: each command, flag, route, parameter, answer
   and refusal, each screen, control, dialog, message and empty, loading or failed state, each event
   it sends or handles, each setting that changes one of these, each rule its store enforces, each
   line it prints, and what it does at its start and its stop.
3. One behaviour is one thing that could be wrong alone. A route with four refusals is five.

The area `shared` is what every entry meets, and a framework often does it where no line of the app
shows it. Answer each point, also when the answer is "nothing":

- what stands before each address, and what an unknown address and another method get
- a body that is missing, broken, too large, followed by text, or has its names in other capitals
- a name twice in a query, a header or an option, an unknown option, `--name=value`
- a page of another site, the headers and the kind of each answer
- the door, the start, each setting with its default and its refusal, the lines of the log, the stop

Write one JSON object:

```json
{"files": ["viewer/export.go"],
 "behaviours": [{"id": "export-1", "what": "The reader saves the list as a file.", "source": "viewer/export.go::save"}]}
```

- `files` is every source file you read whole, from the checkout's root.
- `id` is a name of its own in this list. It stays the same for every later reader.
- `source` is the app's file that does it, as `path::symbol`.

Answer with the file's path and how many behaviours it holds.

## Settle each one in the book

You need the app's checkout, the book's folder, its module name, the list of the area, and the file
to write your findings to.

1. Load the `ostler-book` skill for the book's words. Never read the source of `ostler`.
2. Take the list one behaviour at a time, with its code open. Find it in the book, and hold every
   fact of it against the code: the text, the limit, the order, the wait, what is stored and sent,
   and what happens when the store or another company gives no answer.
3. Name what the list itself missed, as you meet it in the code.
4. Take each sentence between triple quotes in the files of the book you read. A builder may not
   rely on it. Ask which line of Python says the same fact. When none does, the fact is absent.
5. Read each `assumed` and `asked` in the book, each reason under `unplayed` and `without`, each file
   of its `decisions/` that leaves a behaviour out, and each `leave` line of its `SOURCES`. Test the
   reason as said below.
6. Run `ostler book missing <module> --app <checkout>` and read each file of your area it lists.
7. When the folder of your findings file holds earlier ones, read the latest. Report again each
   hole of it that still stands.

Without a list, make one first as above, before you open the book.

Change no file of the book or the app. Start no play and no stack.

## What a hole is

- **absent**: no line of the book states it. A sentence between triple quotes states nothing.
- **wrong**: the book states it and the code does something else.
- **unsettled**: the book says `assumed` or `asked`, or leaves it out with a reason, and the code or
  a run of the app answers it.

A decision in which a person who owns the app chose to leave a behaviour out settles it. So does a
reason that the code bears out.

Name a hole only when you read the code that does it. One hole is one behaviour, so a screen with
four missing controls is four. Report them all.

## Write the findings

Write one JSON object to the file you were given, also when you found no hole:

```json
{"settled": {"export-2": "entries/export.py", "export-3": "left out: the owner drops it with the next release"},
 "holes": [{"kind": "absent", "what": "The reader saves the list as a file.", "source": "viewer/export.go::save", "element": "", "behaviour": "export-1"}]}
```

- `settled` names each behaviour of the list that has no hole, with the file of the book that says it,
  from the book's folder, or `left out:` and the reason. A behaviour under neither key sends the
  findings back to you.
- `kind` is `absent`, `wrong` or `unsettled`.
- `what` says in one sentence what a user or a caller does and what they get.
- `source` is the app's file that does it, from the checkout's root, as `path::symbol`. An entry
  whose file the app does not hold is dropped.
- `element` is the book's item it belongs to, or empty when the book has none.
- `behaviour` is its `id` in the list, or empty when the list missed it.

Answer with the file's path, how many behaviours are settled, and how many holes of each kind it
holds.
