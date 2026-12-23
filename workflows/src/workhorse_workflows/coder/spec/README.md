# spec

The spec subflow of the coder workflow. One owner agent writes a story's behaviour model and the claims it implies into the service's Python book before any code exists, and the run checks the book with `ostler book check --before-build`, which passes a pointer to code nobody has built yet. A story that names a service with no book fails the run, and a story that names no service passes with no turn.

The write state is entered at most three times per handoff. A blocked turn or a spent count asks through Resolve and writes again with the answer as the work's note. A turn that finds the story cannot be specified as written reports itself blocked and asks the same way.
