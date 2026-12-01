# review

`workhorse-coder run review --params '{"base":"main"}'` reads the change each workspace repo holds past `base` (its trunk when unset), plus uncommitted edits, in fresh sessions. The CLI's own reviewer reads it where one ranks first, otherwise the brief does, and a second fresh turn confirms or drops each candidate. The run ends at `review.md` and `review.json` under its run directory and files nothing in any work list.
The flow fails when nothing could be read or a reading changed a checkout. `story` and `epic` add the story's obligations to the reading, and with no `base` each repo is read from the story's first commit. The reader of the obligations is handed the story and never the plan, because a plan can misread the story and a reader who holds it judges the code against the misreading. `reviewer` forces one reviewer by name, and an unknown name fails the run. `bases` maps a repo path to the commit to read it from and wins over `base` and the story range, and a repo it leaves out is not read. `repos` points the reading at those directories alone and replaces the workspace's repos. `strict=false` returns the status `unread` instead of failing, which is how `dev` calls it. 

| CLI | Its own reviewer | How the session reaches it | Rank |
|---|---|---|---|
| claude | `claude-code-review` | the `code-review` skill | none: it caught 1 of 5 known defects and the brief 3 on this set plus one change from a private repository |
| copilot | `copilot-code-review` | the `code-review` agent of its task tool | first |
| codex | `codex-review` | `codex exec review --base <base>` from its shell | none until a comparison counts it |
| opencode | `opencode-review` | `opencode run --command review <base>` from its shell | none until a comparison counts it |
| antigravity, pi | none shipped | | |

The brief is the last rank on every CLI, and the only one on claude. A reviewer with no rank runs when `reviewer` names it and in `review_compare`.

`ReviewClosing`, registered as `review_closing` and reached by handoff from `dev`, runs one fresh turn that reads a repair and marks each finding `closed`, `decline-accepted` or `open`.


## review_compare

`workhorse-coder run review_compare --params '{"kept":"<file>"}'` reads each change of a kept set, a list of past changes with a known defect, with every reviewer the run's CLI offers (`reviewers` narrows the list), one at a time. Each reading runs the `review` flow in a detached git tree of the change's repo at its `head`, with `base` as the start, so the reading sees that code and nothing else. The tree is removed after the reading. A reading that ends `unread` is a row marked unread. The run ends at `compare.md` and `compare.json` under its run directory, with one table row per change and reviewer and one summary line per reviewer. A known defect counts as caught when a confirmed finding names its file within 15 lines of its line. No model judges the match. With no `kept`, the run reads `kept-stablemate.toml` beside this file, with each `repo` resolved against the run's repository.

A kept file holds one `[[change]]` per entry with `name`, `repo` (a path, relative to the file or absolute), `base` and `head` (shas), and one or more `[[change.known]]` with `path` (relative to the repo), `line` and `defect`:

```toml
[[change]]
name = "example"
repo = "../api-service"
base = "<sha before the change>"
head = "<sha after the change>"

[[change.known]]
path = "src/handler.py"
line = 42
defect = "what is wrong there"
```

To add a change, find a commit range whose defect a person confirmed later, check that `head` holds the code at the line named, and append its entry. A CLI's own reviewer is ranked first in `reviewers.py` only when it catches at least as many known defects as the brief on that CLI's run of the set.
