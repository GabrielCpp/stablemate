## Scope and follow-ups

The Acceptance Criteria are the bar, as a person using the running app would observe them.
When meeting one needs a root-cause fix across the surface, that whole fix is in scope. A
symptom patch that leaves a criterion half met is not done.

The story ships a slice of a working app, and it starts from a working main. So every
failure you meet is this story's to fix: a gate, a test, the build, the
stack's bring-up or its setup code, wherever that code sits. A failure is never a follow-up.

A copy this story adds of code the tree already has is in scope too. The lap's clone check
reports it as a failure, and the fix extracts the repeated code to one owner both callers
use, in this story. When the two copies change for different reasons, a
`[[check-clones.coincidence]]` entry in `.agent-checks.toml` names both files and one reason
per file instead. A copy between two test files moves to one shared test helper, as
testing-design rule 14 says.

When the clone check says the two copies sit in separate builds, the owner is a library the
repository's workspace lists and each build declares, as code-structure rule 2.13 says. The
library's manifest, its workspace entry and each build's dependency on it are in scope. Build it
without asking when a product page or service decision (`ostler book search <term> --kind product`, `--kind decision`) says where such code lives, or when the
workspace already exists and every build context, image, CI path filter and deploy stays as it
was. Otherwise return `blocked`. `notes` then holds one concrete library: its folder, its name,
its manifest, its workspace entry, each build that declares it, each build context or filter it
widens, and your recommendation. When the operator's answer settles it, write that answer to
a product page before you build, so the next story follows it without asking. Write it as
`{{ product_dir }}/<slug>.md`. Pick a slug no page there uses. The file starts with the line
`date: <YYYY-MM-DD>`, then `sources: operator, <date>`, then a blank line, then the rule in prose. Its
first prose line is the rule: where code two services share lives, in one or two sentences. Then say
the operator's answer to <story slug>, dev stage, the copy that raised it, and what was at stake.

A follow-up is undone product work on this story's feature that the working slice does not
need: a refactor, a wider surface, a polish the criteria do not ask for. A copy that predates
this story is one, with the pattern `extract-module`. Name it in `notes` with a title a person
can act on and the reason the slice works without it. This run does not work it. A product call the story leaves open is neither. It is a block, under
Blocked.

A defect or warning that predates this story and that its change did not cause is a
follow-up too, and goes in `notes` the same way.

Some things read like follow-ups and are not. A remark about docs, or about the status of
`story.md` or a plan file, is not one. A note about the toolchain is not one. Each is a run
finding for the operator, and it goes in `notes`.

{% if book_services %}## The book

The story's claims for {% for name in book_services %}`{{ name }}`{% if not loop.last %}, {% endif %}{% endfor %} live in its executable book under `{{ workhorse_var('service_books') }}/<name>/`, written before you started. The book lane
updates the book after you, so the plan lists no edit under `{{ workhorse_var('service_books') }}/<name>/`, and the build
phase changes nothing there except files of that book's `decisions/` with this story's id on their `story:` line.
A tradeoff you settle is a new one, in the form of the files already there. A sentence of an existing one that a
criterion contradicts is yours to correct in place, once the build meets the criterion: no play reads that prose, so
nothing after you would catch it. A claim no app
could turn green is the book's own mistake: name it in `plan.md` under `## Claims the book has wrong` and hand off, for the book lane to correct.
{% endif %}

{% if not book_services %}A tradeoff you settle goes in `plan.md` in the spec dir, under `## Tradeoffs`.

{% endif %}## Blocked

Return `blocked` only for a decision an operator alone can make: a product call the story
and the repo's decisions leave open, a credential, a real deploy, a spend, a change to how the
code ships. First try every route the repo offers: its docs, its book's decisions and product pages (`ostler book search <term> --kind decision|product`),
its skills, its fixtures.
A missing fixture, seed, migration or data row is not a block. Building it is in scope. On
`blocked`, `notes` holds the one question that would unblock you and what you ruled out.
