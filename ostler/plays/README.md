# Desktop plays

`desktop_notes.py` is a small notes window with an accessibility tree. Two plays drive it on the machine that runs
them, and both need a desktop session and the `desktop` dependency group. `make test-desktop` runs them.

- `test_book_desktop_play.py` plays it from a format 0 book.
- `test_book_desktop_play_v1.py` plays the format 1 book under `book/services/stablemate/notes`. The book's stack
  marks `notes` as a desktop service, and its template gives the command that launches the window.

The format 1 book also plays from the command line. Copy `book/` to a folder outside this repository, point
`STABLEMATE_ARTIFACTS_DIR` at it, and run from the repository root:

```bash
STABLEMATE_ARTIFACTS_DIR=/tmp/notes-book uv run --group desktop ostler book run services.stablemate.notes
```

The journey `KeepANote` saves a note and hears it saved. The journey `LoseANote` refuses one and hears the refusal
at once. The journey `PinANote` pins a saved note, and reads the focus and whether Pinned is off or checked. The journey
`KeepANoteThroughARestart` restarts the app and finds the note kept. The journey `ForgetANote` clears the app and
finds no note.
