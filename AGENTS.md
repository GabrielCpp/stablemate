# Commit

Load [commit](~/.agents/skills/commit/SKILL.md) before you stage or commit anything. It holds the
procedure: one concern per commit, staging by explicit path, and a subject
release-please can read. The `commit-msg` hook rejects a subject that breaks it, and
`--no-verify` only gets an unreleasable commit in.

## The checks run once, when the work is finished

`farrier checks all --since <the commit you started from>` runs every check this
repository declares over all you committed, lint included, and reports every failure
together. Who runs it depends on the session:

- **With a person in the conversation:** they run it. Do not run it, and do not run lint.
- **Inside a workflow:** the workflow runs it after your turn. Do not run it.
- **Alone, with neither:** run it once, after your last commit. Repair everything it
  reports, commit the repair, and run it again.

---

## The book comes first

Each service has a book under `services/<repo>/<name>/` in the artifacts folder, or
`services/<name>/` in a repository that keeps its book (`book.home: repo`). Below,
`<module>` is `services.<repo>.<name>` or `services.<name>`. The book's Python
states what goes in, what is decided and what comes out of every page, call and
command, with one item in each file. Its `decisions/` folder says why. Read the book
before the code whenever the question is *what* something does, *why* it is so, or
*how a user reaches it*:

```bash
ostler search "<question>" [--root books,pages,manuals,systems,docs] [--service <module>] [--kind use-case|rule|endpoint|interaction|action|journey|screen|decision|company|team|product|question|event|outside]
ostler book explain <module> <Name>            # one item, its file, what uses it and why
ostler book decisions <module> [--story <id>]  # each decision and the story behind it
ostler book pages [--level company|team|product]      # the pages above every service, one line each
```

A use case from a manual says on its `status:` line whether the app keeps it. "nothing
found" means no page says it, so the behaviour is undecided. "could not search" means
the search broke, and says nothing about the product.

The book says what the app does today. A manual or a design page says where the product
is going. Search marks a part that is not built yet as planned and names the story that
delivers it. Until that story ships, the book holds for that part.

A grep over source that starts before a search over the book gets it wrong wherever
the code has a legacy twin. Read the code to learn *how it is implemented*. A story
writer and an implementer both read the decisions a story touches before they write.

Four books hold the rules: service, product, team and company. Agents write service
and product pages. People write team and company pages. When two disagree the order
of authority is company, team, product, service decision, story. Report a conflict
and settle neither side. A story never overrides a page: the page changes first, with its
owner's approval. A page ahead of the book is planned work when a story delivers that
part, and no conflict.

## A story is done when the book plays it

The story's delta lands in the book in the same change as the code. Finished means
all of:

- Every item the story changed states the new current behaviour, in its own file.
- Every assumption or tradeoff settled for the story is a file under the
  book's `decisions/`, or a line in the decision that already covers it.
- `ostler book check <module> --app <code repo root>` passes.
- `ostler book run <module>` is green on the story's code.

A service with no book gets a book first, from the okf-book workflow
(`workhorse-okf-book run`) or by hand. The `ostler` skill carries
where the book lives, how its branch lands, the format and the bar.

---

## Private project names stay out

This repo is public. A private project name never enters a tracked file, a path or
a commit message. Write a neutral placeholder instead: acme, globex, api-service,
web-app, mobile-app, example.com. The list lives in `$STABLEMATE_PRIVATE_NAMES` or
`$GIT_DIR/private-names`. Never print it or copy it into a tracked file.

`farrier checks all` refuses each new line and each new commit message that carries a name.
Run it before you push, because a pushed name is public. A name already in
history needs `git filter-repo --replace-text`, not a removal commit.

---

## The system design binds the code

Each folder under `[design-guard]` in `.agent-checks.toml` is built from one system's
design pages. They live in the folder `ostler path systems` prints, beside the repository's service books. Read the system's pages
before you change its code, and use its words for every file and public type.

`farrier checks all` holds the finished work to the design. It refuses a file or a public type
named with a word the design does not hold. It refuses a new file under a folder or a
module that starts with no name the system owns: a page, a term or a contract item. It
refuses a contract item the commit stops matching. It refuses a state a page lists that
the commit leaves without a public method, and a new public method on a workflow whose
page lists no such state. It refuses a new flag or a new environment variable that no page
states. It refuses new code under no mapped folder once the table lists `unmapped`.
The check gives the same answer on every try.

A second check holds a change of the pages themselves. It refuses a page that breaks the page format,
a link that reaches nothing, and a word no page defines. It reads the staged and committed pages alone, and a
defect that was there before the work passes.

Change the code to match the design. When the design itself is wrong, stop and
bring the change to the operator before you edit a page.

A commit changes one system. A commit that touches the folders of two systems is refused.
The refusal names each system and its files, so the commit can be split. A file under no
mapped folder belongs to no system here.

A commit that adds a parameter or a field under a mapped folder names who asked for it. A sentence of the system's pages asks for it, and the check finds that sentence. When no page asks, delete the addition, or add a line `Unasked: NAME, REASON` to the commit message so the operator sees it in the log.

---

## A file-length ceiling never rises

When a file grows past its ceiling, split the file and never raise the number.

A commit that raises the ceiling of an entry is refused. A commit that adds an entry is
refused unless it drops an entry with a ceiling at least as high. A rename or a split
moves a ceiling that way, by dropping the old entry in the same commit. A lowered or a
deleted entry always passes. A ceiling that is not an integer is refused.

---

## A test is not a caller

Code that no production code calls is dead weight. A test that calls it proves the code
runs. It does not prove anything needs it.

`farrier checks all` refuses work that adds a function, a method or a class that only a test
reaches. It refuses work that removes the last production caller of a definition and
leaves a test calling it. Delete the code, or wire it to its production caller in the
same change.

A reference is a name, an attribute, a keyword, an import, an identifier inside a string,
an identifier in a `pyproject.toml`, or an identifier in a backtick span or a fenced
block of a Markdown file. A definition's own lines never count, so recursion is not a
caller. A reference in a test file never counts.

A dunder name, a `pytest_` hook and a definition under a decorator that registers it are
exempt. A method named by `hooks` under `[check-production-callers]` in
`.agent-checks.toml` is exempt when its class inherits from a class outside the repo.

A name that callers outside the repo use goes in backticks in the Markdown that tells
them. That mention counts as a caller.
