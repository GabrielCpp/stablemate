# tui

The terminal client behind `groom tui`. It is a second client of the unchanged groom server: it reads the same `/ws` frames the browser reads and sends the same `watch` and `answer` commands.

`commands.py` gives every option of `../assets/options.json` its action in the terminal. The browser reads the same file.
