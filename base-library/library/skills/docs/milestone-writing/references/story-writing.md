# Write a story a person can approve

A story asks one person to approve one unit of work. That person reads it once, with
no code open. A story serves them when it states the problem it takes, the changes
it delivers, and where the work starts. **Every story is a vertically sliced increment
presumed to be shipped individually to production:** never rely on a later story to make a
migration safe, finish a half-wired entry point, or reconcile a temporary public interface.
For Expand -> Migrate -> Contract rollouts or multi-story manual evolutions, each story
explicitly owns and updates its own valid `## Contract`, manual state, and service book.
This skill holds the three parts, the title, where the rest of what you know goes, and the check.

[[contract-writing]] holds the sorting of each claim to its layer. Run its step 2 on
your claims before you write a part.

## The three parts

A story holds exactly three parts, in this order, with no part inside them. Parts a
tool writes and reads, such as dependencies, do not count.

- **Context.** Prose with no list. It opens on the whole problem, as the parent of
  the story states it, and links that parent. Then it says which part of that
  problem this story takes, and that other stories take the rest. It says who meets
  that part today, what it costs them and what they get. It links the design page or
  the book the story changes. A story that reads as the whole problem hides how far
  the problem reaches.
- **Acceptance criteria.** One to seven lines. Each is one sentence of at most thirty
  words: one thing a person does and sees once the story ships. A line may link the
  page that holds its cases. A story that needs an eighth line is two stories.
- **Technical notes.** List lines only. Each is a place in the code and what starts
  there. No rule lives there.

The story stays under 350 words above its notes.

The front matter names under `delivers:` each registered milestone material unit the story makes
true (created/edited via `ostler create story` / `ostler story edit <id>` with full body on stdin;
`forbidden-shapes` blocks raw writes to `story.md`):

- `manuals/<slug>/manual#U<n> steps <first>-<last>` (or `step <k>`, or `#U<n>` for the full use
  case or a `[REMOVE]` deletion; sibling versions use `manuals/<slug>/<file-stem>#...`)
- `features/<slug-path>/page#<section-slug>` (or whole-page `features/<slug-path>/page`; nested
  product pages follow `features/<parent>/<child>/page#<section-slug>`)
- `mockups/<slug>/mockup#<unit>` (matching `data-delivers="<unit>"`) or
  `mockups/<slug>/mockup#layout` (matching `data-delivers-layout`)
- `systems/<system>/<page>#<ContractItem>` (for every `### \`Name\`` public interface contract item
  or `## <Section>` on a registered `services/<repo>/systems/` page)

An open story owns each manual step alone, and a story delivering later steps (`3-5`) depends on
the story delivering the preceding prefix (`1-2`). Technical or algorithmic stories slice alongside
user-facing stories inside the same milestone: a backend or runtime story can land as a standalone
prerequisite delivering `systems/<system>/<page>#<ContractItem>` (blocking downstream UI stories
via `## Dependencies`), or co-deliver a system contract with the manual step, feature rule, and
mockup control that expose it. Either way, its acceptance criteria state observable behaviour or
repeatable checks (offline eval threshold, latency or fallback behaviour, API contract response),
never unit-test counts. A part that stays planned after the story ships is left out of its list.
When the story needs something a page contradicts, the page changes first, with its owner's
approval. `ostler milestone check-split <milestone>` mechanically proves **100% claiming of every
material registered in `milestone.md`** (`manuals/`, `features/`, `mockups/`, `systems/`) with
zero collisions; `ostler system-design gaps <milestone>` reports uncovered places on linked
`systems/` pages.

## The title

Name the subject and what happens to it, in a sentence a stranger can parse. A label
a person reads on a screen goes in double quotes, or the sentence does without it.
A title that names one control makes the problem sound as small as that control.
Name the thing the person is trying to reach.

## A criterion states a change

Each line states what is new, or what must be done. Three kinds of line are no
criterion:

- **What stays the same.** It is a constraint on the work. Leave it out.
- **A case of a rule.** The rule and its cases live on the design page or in the
  book. The line states the change and links that page.
- **What a test can count.** A story about a mechanism states what must be done, in
  plain words, and what the person who asked for it can then watch.

## What the story does not carry

Writing a story turns up more than the story holds. Each kind has an owner:

| What you found | Where it goes |
|---|---|
| How the product behaves, case by case | The design page or the book of the service. Write it there first, then link it. |
| A choice no page holds yet | One sentence in Context that names the choice. The design page takes it once the owner agrees. |
| A behaviour no page holds and you cannot write there | A list beside the story, reported with it. Never a part of the story. |
| How the work is built | The shared skill for that mechanic. With no such skill, report the gap. |

## Check it

Run the check of [[contract-writing]] on the story. It reads a page with a `Context`
or an `Acceptance criteria` part as a story. Then hand the story alone to the cold
reader that skill describes.

Done when the check exits 0, the reader restates the change and who it is for, and
its list of terms it could not place is empty.
