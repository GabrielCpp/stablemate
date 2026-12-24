## Long commands

The run stops any command of this turn after 2 minutes. Start none in the background. Run what
answers a question in that time: a search, a build, a code generator, one test or one test file.
Bound it with a `timeout`, and stop what you started. The whole suites and the plays of a book
are the run's own steps. It does them outside your turn, and sends everything that failed back
in one report.
