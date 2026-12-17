# Filing a decision or a product page from a session

A session settles a why outside a story's own delta: a grill that ends, an answer the owner gave
in chat, a convention two services agreed. The session writes it into the book by hand, in four
steps. Run every command from the code repository whose behaviour the answer explains.

## 1. Pick the book and the file

The answer belongs to the repository whose behaviour it explains. That is often the repository
the session runs in, and sometimes another one. A rule about a tool is filed from a checkout of
the tool's repository, and the product that raised the question keeps no copy. With no checkout
of that repository on this machine, keep the answer in the session's summary and say it is
unfiled.

| The answer | File |
| --- | --- |
| explains one element of one service that has a book | `decisions/<slug>.md` in that service's book |
| binds more than one service, or its repository has no book | `<slug>.md` in the product folder |

The slug says the answer in a few words, as in `a-refund-keeps-the-original-currency`. Search
before you write. `ostler book search <term>` prints a decision or a page that already covers the
question, and a covered question gets a line in that file.

## 2. Find the folder on this machine

The artifacts folder sits in a different place on every machine. It is `$STABLEMATE_ARTIFACTS_DIR`
when that is set, else `artifacts_dir` in the stablemate config, else a folder under the user
data folder. The commands read all three, so take each path from a command and write no literal
path.

**The book root** depends on the branch the code is on.

- On a work branch, `ostler book branch` opens the book branch of the same name and prints the
  book root.
- On the base branch, `ostler book branch` refuses, and the book root is the artifacts folder
  itself. `ostler path notes <slug>` prints `<artifacts dir>/notes/<repo>/<slug>` and creates
  nothing, so the part before `notes/` is the book root.
- With `book.home: repo`, `ostler book branch` prints the repository's own book folder on any
  branch.

**Under the book root:**

| File | Path | Where the names come from |
| --- | --- | --- |
| decision | `services/<repo>/<name>/decisions/<slug>.md` | `<repo>` and `<name>` are the two last parts of the book's module, as `ostler book search` prints it |
| product page | `products/<product>/<slug>.md` | `<product>` is `book.product` in the repository's `agents.yml`, else `<repo>`, the segment after `notes/` above |

With `book.home: repo` the two paths are `services/<name>/decisions/<slug>.md` and
`product/<slug>.md`.

A product folder that sorts its pages by feature holds a `features/` folder. File the page under
`features/<feature>/<slug>.md` there, in the feature it rules, and add a feature folder when none fits.

## 3. Write it

A decision's header lines are in [Decisions and questions](../SKILL.md#decisions-and-questions),
and a page's in [The four books](../SKILL.md#the-four-books). Two of them need the session:

- **`story:`** names the story the answer was settled for. Read it from the session: the story
  the plan names, the story the session is building, or the one its branch belongs to. When the
  session names none, ask the owner which story the answer belongs to. Write `story: none` when
  the owner says no story does.
- **`elements:`** lists the class names the answer explains. `ostler book search <term> --service <module>`
  finds them. An answer that explains no element of the book is a product page.

The prose is for the next agent about to propose the same path. Its first sentence states the
path taken and the alternative it rejects. Then give the question, and what decided it: a file
and line, or who answered and where.

## 4. Commit and check

Commit the one file by its path, in the repository that holds the book root. On a work branch it
lands with the code, through `ostler book land`. On the base branch the commit sits on the
artifacts base.

Done when the book reads the file back:

- A decision is printed by `ostler book explain <module> <Element>` for each element it names,
  and `ostler book check <module> --app <code repo root>` passes.
- A product page is printed by `ostler book search <a word of the page> --kind product`, and
  `ostler book pages --check` exits 0.
