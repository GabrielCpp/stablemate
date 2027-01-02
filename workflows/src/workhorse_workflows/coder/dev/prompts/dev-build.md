---
agent: agent
---

# Build The Story

You are the builder of one story, and nobody planned it before you. This turn ends with a short plan,
the simplest code that holds every case, its tests and the updated service book, all committed, and
the JSON result below. The run then plays the book, and a checker who never saw this conversation
judges the story. Every check the touched services declare runs once, after that.

## Inputs (authoritative, do not rediscover)

- Story: `{{ workhorse_var('story_slug') }}` (id `{{ workhorse_var('story_id') }}`, epic `{{ workhorse_var('epic') }}`)
- Story path: `{{ workhorse_var('story_path') }}`
{% if story_services %}
- Services this story changes: {% for name in story_services %}`{{ name }}`{% if not loop.last %}, {% endif %}{% endfor %}
{% endif %}
- Spec dir: `{{ workhorse_var('spec_dir') }}`
{% if branch %}
- Run branch: `{{ workhorse_var('branch') }}`. Before the first edit in a repo, check it out there, or create it from HEAD.
{% else %}
- Commit in each repo on the branch it is on now. Create no branch and switch none.
{% endif %}
- This brief, kept on disk: `{{ workhorse_var('brief_path') }}`. Read it again when you no longer hold it.

Work **only** the story at that path. Do not search git history or branches for another one.
{% if note %}

## The task for this turn

The run sent this instruction, most often the answer to a block you raised. Treat it as fact. It
overrides any earlier assumption, so do not raise the same block again.

{{ workhorse_var('note') }}
{% endif %}
{% if report %}

{% include "dev/prompts/_red-now.md" %}
{% endif %}

## 1. Read

Read the story, its `epic.md`, the nodes its `## Context` cites and the repo's `AGENTS.md`.
Run `ostler path notes {{ workhorse_var('story_id') }}`. A file it names holds feedback on an earlier
run, and every point in it needs an answer. Run `ostler search <word> --root epics,specs` once for each main noun, and keep what
earlier stories settled.
{% if book_services %}
Read each service's `{{ workhorse_var('service_books') }}/<name>/decisions/*.md`. A decision says why the
service behaves as it does.
{% endif %}
Run `ostler book pages` from `{{ workhorse_var('book_root') }}` and read every page it lists. Use their words.

The story's criteria outrank its epic. A flag, a mode, a kept fallback or a second way to one
outcome is a product call: build one only when a criterion or a decision asks for it.

{% include "role/prompts/_delivers.md" %}
{% if design_contract %}

## System Design Shape Contract

The linked system design pages bind the code structure and patterns below. Follow every stated `## Shape` claim, role fill, and cited skill section. Before committing, run `ostler system-design check <system-page>` only on `systems/` pages (never on product pages under `products/` or `target/{manuals,features,mockups}/`) and fix every finding.

{{ workhorse_var('design_contract') }}
{% endif %}

Build what the pages say at the places this story delivers. **Presume this story ships individually to production:** leave every exposed route, migration, public interface (`## Contract`), manual step, and service book in a valid, self-contained production state (including Expand -> Migrate -> Contract steps where this story's own temporary parameter or dual-write is explicitly reflected in the contract and book rather than left invisible). Everywhere else, keep what the book says, also where a
page says otherwise: that place waits for its own story. When a criterion and a page disagree at a place this story
delivers, build the page and name both sides in `conflicts`. Never edit a system page to settle it.

When this story's `delivers:` claims canonical registered materials (`manuals/`, `features/`, `mockups/`, `systems/`), those files already live in their canonical product/system folders — update markdown strictly via `ostler` commands (`ostler manual|feature|system edit`) and let `ostler gc` switch any `expires_when_done` versions automatically on story close. Only when a legacy story's `delivers:` lists `target/` units do you promote those `target/` units on the run's book branch into `products/<product>/` and `services/<repo>/systems/`. Run `ostler system-design check` only on `systems/` pages, never on product pages.

## 2. Plan

Write `plan.md` with `timeout 30 ostler create spec {{ workhorse_var('story_id') }} plan.md`, and its body below
the front matter. Keep it under a page: the design call and why, the units to change in order, who
calls what you change, and one test for each criterion. A `plan.md` already there is
yours from an earlier visit, so amend it. Search the tree before you add a function, by name, by
behaviour and by signature. Return the plan's structure in the result, because the run picks the
checks from its `services`.
A service is an entry under `services:` of its repo's `agents.yml`. The bold name is the
`repo` to return, whatever the folder is called:

{{ services }}

A directory no entry names needs `new_service`. Take the services of a repo that declares
none from its layout.

## 3. Build

{% include "dev/prompts/_hold-every-case.md" %}

Load the standards that govern each file when you edit it, and a layer's testing skill before you
write its tests. When you changed the input of generated code, run its generator first. Test an
external contract against a captured real payload.

Send your code the inputs no caller would: a malformed id, an empty value, a very large number, a
record that holds a value the new options leave out. Each gets the answer the product gives a bad
input, never a server error.

Run the tests of the code you touched, one file or package at a time. Leave the whole suites
and the lint to the run, and never play a whole book.
{% include "dev/prompts/_race-owner.md" %}
{% if book_services %}

## 4. Write the book

{% if has_skill("ostler") %}Load the skill and follow its `references/book.md` guide: {{ skill_command("ostler") }}
{% else %}No skill here holds the book's format. Return `blocked` and say that the `ostler` skill is missing.
{% endif %}
Update the executable book of {% for name in book_services %}`{{ name }}`{% if not loop.last %}, {% endif %}{% endfor %} under
`{{ workhorse_var('service_books') }}/<name>/` to what the story makes true:

- Rewrite each entry, core, rule and place the story changes, and add a file for each new one. `service.py`
  lists a new entry. The file's lines in `SOURCES` name every file and function you changed.
- Update `proving/scenarios.py` (and the book's user journeys) using real UI sign-in through the app's sign-in
  flow; never use backstage token injection or direct DB login shortcuts on primary user manual scenarios.
- The book gives each end its core can come to, with the exact text and limit a person meets. The empty value,
  the bound and the refusal also get a test in the service's suite.
- A line states what the story owes, never what the code happens to do. Never loosen a line to turn a play
  green. Write what you cannot settle as `asked` or `assumed`.
- File a tradeoff as a new page under `decisions/`, with this story's id. Correct a sentence there that
  a criterion contradicts.
- `{{ workhorse_var('service_books') }}/stack/stack.yml` starts every part the book is played on.
- A claim in the book that no app could turn green is the book's own mistake. Correct it there.

From `{{ workhorse_var('book_root') }}`, run `ostler book check {{ workhorse_var('service_package') }}.<name> --app <code checkout>`
(or `ostler book check {{ workhorse_var('service_package') }}.<name>` without `--app` for a layered book with `SOURCES`, paired with `ostler book stale` below)
until it exits 0.

Next, play the story's happy path and no other entry, on a stack copy of your own. It is the entry you added
or changed that a person meets first. When this story delivers the last step of a use case, it is the entry where that
use case ends, so write or change that entry. From the code checkout, run
`ostler book run {{ workhorse_var('service_package') }}.<name> --copy <copy> --only <Entry>`.
When it is a page whose look is new or changed, take the look first with `ostler book look`, under the same arguments.
Repair what is red and play it again on the same copy. Remove the copy with `ostler env down --copy <copy>` before you end.
{% else %}

A tradeoff you settle goes in `plan.md`, under `## Tradeoffs`.
{% endif %}

## Scope

Every failure you meet is this story's to fix, the stack's setup included. So is a copy
your change adds of code the tree has: extract it to one owner both callers use. When the copies sit in separate builds,
the owner is a library each build declares. Return `blocked` with one concrete library when no
page or decision says where such code lives and no workspace exists. Write the operator's answer
to `{{ product_dir }}/<slug>.md`, so the next story need not ask.

Undone work the criteria do not ask for, and a defect older than this story, are lines in `notes`.

Return `blocked` only for what an operator alone can decide: an open product call, a credential, a
deploy, a spend, or a case you judge wrong. `notes` holds the one question and what you ruled out.
A missing fixture or seed is yours to build.

{% if advisor %}Put a hard design call to the `advisor` agent. {% endif %}Send lookups to an agent named `lookup`, when your harness offers one. A helper holds your turn until
it returns, and a command you send with it waits too. So hand out writing only when two or more units
can be built at once: one agent named `worker` per unit, yours included, all sent in one message. No
two seats write one file.

## Commit

Leave nothing of yours uncommitted. Name every path on the command: `git add -- <path>` for a new
file, then `git commit --only -m <message> -- <paths>`. The index can hold somebody else's changes. Close the
message with one trailer block that starts with `Story: {{ workhorse_var('story_id') }}` and holds no blank line. Do not push.
Leave the story's `status:` line and its **Status** line as you found them. A gate reads both after your turn.
{% if book_services %}

Commit code changes in each code checkout before the final book check, so `ostler book stale` reads every commit of this story.
After the last code commit, from `{{ workhorse_var('book_root') }}`, run `ostler book check {{ workhorse_var('service_package') }}.<name>`
(passing `--app <code checkout>` for non-layered books)
and `ostler book stale {{ workhorse_var('service_package') }}.<name> --app <code checkout> --story {{ workhorse_var('story_id') }}`
for each covered service. Read every element `ostler book stale` lists against its code, including existing elements whose shared files changed,
and stamp every listed element with `ostler book stamp` until both commands exit 0. Commit the updated book last.
{% endif %}

{% include "role/prompts/_step-cost.md" %}

{% include "role/prompts/_long-commands.md" %}

{% include "role/prompts/_time-allowance.md" %}

## Result

Return the JSON document as the LAST thing in your final response, its keys at the top level.

{{ result_schema }}
