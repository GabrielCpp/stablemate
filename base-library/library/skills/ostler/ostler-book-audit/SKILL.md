---
name: ostler-book-audit
description: "Audit a service book against its app: read the app's code file by file and name each behaviour the book leaves out, states wrongly, or leaves unsettled. Load when asked whether a book covers its app, when asked for a book's coverage gaps, or when a book's writer sends you to read the finished book."
tags: [docs]
---

# Audit a service book

Find every behaviour of the service that its book leaves out or states wrongly. The book's own
commands compare files and the lines that were written, so a behaviour nobody wrote leaves them
green. A file of the app with one line in `SOURCES` can hide ten behaviours.

The reader is a session that did not write the book. A writer reads their own gaps as filled. When
you wrote this book and can start a subagent, start one and send it here. Take nothing the book
says of its own coverage as proof.

You need four things from whoever sent you: the app's checkout and the source folder in it, the
book's folder, its module name, and the file to write your findings to.

## Read from the code

1. Load the `ostler-book` skill for the book's words. Never read the source of `ostler`.
2. Go through the source one file at a time. List what a user or a caller can do and see there:
   each command, flag, route, parameter, answer and refusal, each screen, control, dialog, message
   and empty, loading or failed state, each event it sends or handles, each setting that changes
   one of these. The app's tests and test doubles are no behaviour.
3. Find each one in the book, and hold every fact of it against the code: the text, the limit, the
   order, the wait, what is stored and sent, and what happens when the store or another company
   gives no answer.
4. Read each `assumed` and `asked` in the book, each file of its `decisions/` that leaves a
   behaviour out, and each `leave` line of its `SOURCES`. Test the reason as said below.
5. Run `ostler book missing <module> --app <checkout>` and read each file it lists.
6. When the folder of your findings file holds earlier ones, read the latest. Report again each
   hole of it that still stands.

Change no file of the book or the app. Start no play and no stack.

## What a hole is

- **absent**: no line of the book states it. A sentence between triple quotes states nothing.
- **wrong**: the book states it and the code does something else.
- **unsettled**: the book says `assumed` or `asked`, or leaves it out with a reason, and the code or
  a run of the app answers it.

Name a hole only when you read the code that does it. One hole is one behaviour, so a screen with
four missing controls is four. Report them all.

## Write the findings

Write one JSON object to the file you were given, also when you found nothing:

```json
{"holes": [{"kind": "absent", "what": "The reader saves the list as a file.", "source": "viewer/export.go::save", "element": ""}]}
```

- `kind` is `absent`, `wrong` or `unsettled`.
- `what` says in one sentence what a user or a caller does and what they get.
- `source` is the app's file that does it, from the checkout's root, as `path::symbol`. An entry
  whose file the app does not hold is dropped.
- `element` is the book's item it belongs to, or empty when the book has none.

`{"holes": []}` says the book states everything the code does. Answer with the file's path
and how many holes of each kind it holds.
