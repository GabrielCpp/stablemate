---
name: ostler-book-audit
description: "Audit a service book against its app: read the app's code file by file and name each behaviour the book leaves out, never plays, or fakes in a fixture. Load when asked whether a book covers its app, when asked for a book's coverage gaps, or when a book's writer sends you to read the finished book."
tags: [docs]
---

# Audit a service book

Find every behaviour of the service that its book leaves out or leaves unproven. The book's own
commands count files, elements and interactions, so a behaviour nobody wrote leaves them green. A
file with one named element can hide ten behaviours.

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
3. Find each one in the book.
4. Read every `Unseen` in the book and every file of its `decisions/` that leaves a behaviour out,
   and test the reason as said below.
5. Run `python -m ostler.book missing <module> --app <checkout>`. For each control it lists under
   `Controls no interaction presses`, find what the code does on a press.
6. When the folder of your findings file holds earlier ones, read the latest. Report again each
   hole of it that still stands.

Change no file of the book or the app. Start no play and no stack.

## What a hole is

- **absent**: no element, case or part of the book states it.
- **unproven**: the book states it and no play shows it, though one could. An `Unseen` holds when no
  operation, command or fixture of any book can bring the app there. "It needs an id" or "it needs a
  token" is no reason when a call the book states makes one. A decision whose reason holds leaves no
  hole, `absent` included.
- **shortcut**: a fixture, a journey or a scenario makes its data by a way the app does not have. An
  actor that puts a message on a queue the app's own command fills is one. So is a token no sign-in
  gave.

Name a hole only when you read the code that does it. One hole is one behaviour, so a screen with
four missing controls is four. Report them all.

## Write the findings

Write one JSON object to the file you were given, also when you found nothing:

```json
{"holes": [{"kind": "absent", "what": "The reader saves the list as a file.", "source": "viewer/export.go::save", "element": ""}]}
```

- `kind` is `absent`, `unproven` or `shortcut`.
- `what` says in one sentence what a user or a caller does and what they get.
- `source` is the app's file that does it, from the checkout's root, as `path::symbol`. An entry
  whose file the app does not hold is dropped.
- `element` is the book's element it belongs to, or empty when the book has none.

`{"holes": []}` says the book states and plays everything the code does. Answer with the file's path
and how many holes of each kind it holds.
