# okf_book main

The python book flow, which writes one service book in three layers under `services/<name>/`, or `services/<repo>/<name>/` where the book lives in the artifacts folder.

A book whose `service.py` is in the old form is upgraded. The flow moves the book's folder to `<run_dir>/old-book/`, once, and the owner writes the three-layer book in its place from the code, with the old book as a map for its decisions, journeys and stack. The commit records the old files as deleted. A book the flow upgrades counts as a first book, so its every claim is stamped as read.

Each lap is one owner turn. Then the flow runs `check`, looks for the readers' findings, runs the repository's commit checks, `run` and `missing`, and `stamp --audited` with `verified` for the book's module, then renders and commits. `run` brings up the repository's stack from `stack/stack.yml` itself, so the flow leases no stack copy. The commit takes the book's folder, and beside it the repository's `shared/` and `stack/` and the vendor books under `services/third_party/`. A red command or a refused stamp sends the owner another lap with what it printed, and waits for the operator after three laps. The operator's answer reaches the owner's next turn, and that lap is judged against the cap again.

The owner's session holds the whole book: every lap, every repair of a refused commit and every answer from the operator continue it. A turn that ends without a reply starts a fresh session.

The audit runs inside the owner's turn. The commands count files, elements and interactions, so a behaviour the owner never wrote leaves them green. The owner starts a subagent that loads the `ostler-book-audit` skill and knows only where the app and the book are. The reader changes nothing and writes `<run_dir>/audits/<n>.json`. The flow then reads the last file. No file, a file in another form, or holes with fewer than three readers sends the owner another lap. A hole whose file the app does not hold is dropped. After three readers the run goes on, and `holes` in its outcome names what the last one found. An agent CLI that starts no subagent leaves the owner to follow the skill itself.
