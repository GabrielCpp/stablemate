# okf_book main

The python book flow, which writes one service book in three layers under `services/<name>/`, or `services/<repo>/<name>/` where the book lives in the artifacts folder.

A book whose `service.py` is in the old form is upgraded. The flow moves the book's folder to `<run_dir>/old-book/`, once, and the owner writes the three-layer book in its place from the code, with the old book as a map for its decisions, journeys and stack. The commit records the old files as deleted. A book the flow upgrades counts as a first book, so its every claim is stamped as read.

Each lap is one owner turn. Then the flow runs `check`, the repository's commit checks, `run`, `missing`, and `stamp --audited` with `verified` for the book's module, then renders and commits. `run` brings up the repository's stack from `stack/stack.yml` itself, so the flow leases no stack copy. The commit takes the book's folder, and beside it the repository's `shared/` and `stack/` and the vendor books under `services/third_party/`. A red command or a refused stamp sends the owner another lap with what it printed, and waits for the operator after three laps. The operator's answer reaches the owner's next turn, and that lap is judged against the cap again.
