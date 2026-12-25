# okf-book

Keeps the service books of one repository true to its app. Run it from the app's checkout:

```bash
workhorse-okf-book run                                      # every service agents.yml lists
workhorse-okf-book run --params '{"services": ["api"]}'     # one service
```

Each service has one agent session, which does what its book needs:

- **No book yet.** It writes one from the code.
- **An older form.** The run moves the older book to its own folder and leaves
  `decisions/` and any stack in place. The agent writes the book again from the code with the
  older one as notes.
- **Behind the app.** It reads the code that changed and brings the book up to date.
- **Finished and committed.** It takes no turn.

The agent works through readers that see only what they need. One reader for each area of the app
lists what its code does, before the book is written. Another then finds each listed behaviour in
the book, or names it as a hole. One area is `shared`: what every call and command has in common.

After each turn the run judges the book in this order, and sends the first thing it finds back to
the same session:

1. `ostler book check MODULE --app REPO`
2. the areas: each one listed, each behaviour settled by a file of the book or left out with a
   reason, and no hole in the findings of its last reader
3. the commit checks the repository declares
4. `ostler book run MODULE`, unless the agent says why the app cannot run on this machine
5. for a book it wrote whole, the code no step of that play ran, listed and settled as an area of
   its own when the stack counts lines
6. the commit of the book

A book with an open hole is never committed. The run asks its operator when the agent is blocked,
when the same finding comes back twice, and after eight turns. The answer reaches the agent's next
turn. It ends with one line per book: the turns it took, why it was not played, and for each area
how many behaviours were listed, how many the first reader found exact, and what is left out.
