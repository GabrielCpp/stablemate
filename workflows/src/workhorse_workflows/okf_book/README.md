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

After each turn the run judges the book in this order, and sends the first thing it finds back to
the same session:

1. `ostler book check MODULE --app REPO`
2. the findings of a reader who did not write the book, three readers at most
3. the commit checks the repository declares
4. `ostler book run MODULE`, unless the agent says why the app cannot run on this machine
5. the commit of the book

The run asks its operator when the agent is blocked, when the same finding comes back twice, and
after eight turns. The answer reaches the agent's next turn. It ends with one line per book: the
turns it took, why it was not played, and the holes its last reader found.
