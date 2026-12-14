# assets

The static files `groom` serves under `/assets/`. The `*.min.js`, `*.min.css` and `htm-preact.js` files are third-party builds copied in unchanged.

`options.json` lists the screens, the run tabs and the run actions both clients offer. The browser gets it inside the page, and `groom tui` reads it through `groom/options.py`. A test per client fails when that client lacks an option.
