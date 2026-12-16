---
name: decompose
description: "Load when asked to design something, to 'suggest how to' build it, told 'we need a mechanism to', before a feature, module, cross-module change or second way to do something, or when a fix needs a new file or class. Sends a design of code shape to the system design book and a design of business logic or of a produced format to the product's pages, writes it top-down as pages a person can approve, and keeps no note beside them."
tags: [design, planning]
---

# Decompose

The request gives the problem to decompose. Design it top-down, in the book that owns it,
before touching any code.

A system grows bottom-up when each change is designed alone. Every request then gets a
clean note, the note is fitted to the system as it stands, and the whole was never
designed. So a design is written in one place only, and section 0 says which:

- **The system design book**: one page per system and one page per concept, linked so a
  reader starts at the system and goes one level deeper per link. The system page says
  how the system works. Each concept page states what a person sees the concept do and
  the contract others use it by. The book is the whole, kept current, and it names no
  file. Its names are the only words the code may name things with. Each page's `Shape`
  section cites the skill sections its code must hold, and those skills place the files.
  [references/system-design-format.md](references/system-design-format.md) holds the
  format, how a page reads, and the two-reader test that says when a page is precise
  enough to build from.
- **The product's pages**: the same pages, for what the product does or produces, whoever
  builds it.

**No note is written beside the book.** A design used to leave a note per request: the
problem, the diff, a mapping, slices and assumptions. Each of those has an owner now, and
the section that produces it names that owner. A change to the design is the diff of the
book's pages.

The `system-design` policy holds code to the book when an agent commits. Its checks refuse a
new file or a public type named with a word its system lacks, and a contract item the code no
longer matches. They also refuse a commit of pages that adds a defect to the book.

## 0. Find the book

Ask what the design binds. The answer picks the book:

- **The shape of code.** The design names the parts of a program, and a check holds that
  program's files and public types to its words. It goes in the system design book.
- **What the product does or produces.** The design states business logic, or the form of
  something the product makes, such as a file format, a report or a generated artifact. It
  goes in the product's pages, also when one program of this repository makes the thing.
  The thing made is no part of that program's code, so nothing holds the code to its words.

A request that holds both is two designs, one in each book. The system page links the
product page for what the product does, and restates none of it.

### In the product's pages

Run `ostler path manual <slug>` from the code repository. The product's folder is the one
above the `manuals/` it prints. The design goes in `features/<feature>/` there, at any
depth, and its manual in `manuals/`. Each page opens with the product page's header, which
[[ostler-book]] states, and its `status:` says whether the design is approved. The rest of
this skill applies as written with these differences:

- The front page is the `index.md` of the design's folder, in place of a system page.
- The pages carry no `Shape` section and no line under `[design-guard]`.
- Each `.md` file under `features/` is read as a page, so a sample file is a fenced block.
- `ostler book pages --check` is the format's check, in place of the two commands of the
  system design book.
- Section 5 compares the pages with what the product makes today, and with no file name.
- A format is judged on an instance. One page shows the whole tree of one real case and what
  each file of it holds, and the front page links it.

Done when: you named the folder, its pages and the manual.

### In the system design book

Run `ostler path systems` from the code repository. It prints the folder `systems/` that
sits beside the repository's service books. The `[design-guard]` table of the repository's
`.agent-checks.toml` maps the folders this change touches to their systems. Read the
system page, follow its links to the concepts the change touches, and read the manuals in
the system's `manuals/` folder.

- **No system page.** A system is one entry point: a process a person or a caller starts,
  with its own wiring. A command under it is a feature. Write its page, top-down, from
  sections 1 to 4 below. Move the system's
  manuals from the product's `manuals/` into `systems/<system>/manuals/`, and turn
  their links to the pages that state each rule.
- **A system page exists.** The request is a change to it. Section 2 starts from its
  concepts.

The manuals come first. A behaviour a person meets is a route and a rule before it is a
concept, and [[manual-first]] writes them. A concept that states no rule has no person
behind it.

Done when: you named the pages you will edit or the new ones, and the manuals whose
routes link them.

## The order is the rule

Sections 1 to 4 come from the problem, the manuals, the book and facts about the domain.
Section 5 is the first place the code may enter.

Before section 5 you may read:

- The problem statement or the request.
- The manuals and the book. They are the decided whole, written for this step.
- **Domain facts**: how the game, the business, the protocol or the file format works,
  and measurements about it. A domain fact stays true whatever the system looks like.

Before section 5 you may not read the code or anything else that describes how it is
built: source files, tests, architecture notes, plans, roadmaps, as-built specs,
`AGENTS.md` module lists and memories about the design. Judge a document by its purpose,
not by whether a module name appears in it. Instructions already in your context count
too: do not name a part or a concept after something they list. You cannot unsee what
loaded on its own. Say so in your result and go on. Any design decision it carried
becomes a claim in section 1.

### When the input is a solution

An as-built spec, a design doc or a request like "rebuild X" hands you someone's answer.
Sort each statement into one of three kinds: a domain fact, a requirement, or a design
decision. The facts and requirements feed section 1. Each design decision is a **claim**:
an order of stages, an algorithm, a data structure, a rule. The design does not inherit a
claim. Section 4 either re-derives it from a force or rejects it.

## Fit before you add

A change to a system that has a book climbs down this ladder and stops at the first rung
that carries it:

1. **An instance of a concept.** The behaviour is one more case of what a concept already
   states: one more step, one more check, one more finding. The book does not change.
2. **A wider concept.** A concept's statement grows to cover it, still without "and". Its
   page changes, and its contract gains the item that does the new thing.
3. **A new word or kind** on the concept that owns the case.
4. **A new concept** page, linked from the pages that use it.
5. **A new system.**

A name the code needs and the vocabulary lacks is a question for this ladder. Name the
code after the concept that owns the work, or climb. A word earns its line only as a
domain word a person would recognise, defined by what they see of it.

Say in your result which rung the change sits on, and why each rung above it could not
carry it. A patch that ties one concept to another, such as a flag one reads from the
other or a lap that exists for one case, is a missing rung 1 or 2: find the concept that
owns the case.

Rungs 3 to 5 change the whole the operator approved. Present the new pages and words and
stop. An unattended caller writes the pages, names each new word in its result under
`New design words`, and goes on. The hook asks for the same heading.

Done when: the change sits on one rung, and you can say why each rung above it failed.

## The steps

Each step says what it produces and where that lives. Steps 2 to 4 are written into the
book. The others shape the book and leave their own output with its owner.

### 1. Problem

Hold these four answers before you design. They belong to the page that asked for the
work: the context of a story, or the outcome of a milestone. Read them there. When the
request is a sentence in a conversation, state them in your reply.

- Who feels this, and what do they experience today? One or two sentences in the domain's
  words. No module, class or file names.
- What does done look like to that person? Name something observable, with a number where
  the domain gives one.
- What is out of scope? The neighbouring problems this design does not solve.
- When a person meets the result, their manual comes first, written with
  [[manual-first]]. Each rule its routes link is one the design must hold and one the
  person must learn.

When the input is a solution, list its claims in your working notes, numbered, in the
source's words. They never enter a page as claims.

### 2. Parts and concepts

Work in levels. Finish level 1 before you write level 2. With a book, start from its
parts and concepts and climb down the ladder from "Fit before you add". The levels below
are how a first design is written, and how a new part or concept is shaped.

**Level 1: how it works.** Name every person the system serves first, such as the
operator who runs it and the author who programs it. Each one reaches their use cases
from the system page. Write the system page, and keep it to one screen above its tables.
It opens with its statement and an opening paragraph, then a mermaid diagram of the parts
and what passes between them. `## Parts` lists the parts, one line each, linking its
page: a part is a large responsibility a domain expert would recognise without seeing any
code. For a compiler, the parts are reading the source, checking its meaning and emitting
the target. `## How it works` gives the normal path in 3 to 7 numbered steps, each
linking the part that acts. Then a table maps each use case of the manual to what moves
inside and the page that explains it. The detail of each mechanism lives on that page,
never here. A part is a responsibility, not a stage.

Test the split before going on:

- You can explain it to the user in one paragraph with no technical vocabulary.
- Two different code bases could both fit it.
- No part is named after a stage, module or step of an existing implementation.

**Level 2: concepts.** Give each part its page, and each concept the part needs a page
beside it, linked from the page that uses it. A concept is an idea the person meets,
never a code package, so no concept page holds a folder of its own and the links carry
the hierarchy. A system of more than seven concepts sorts their pages into one folder per
feature, each named under the system page's `## Parts`. Every folder holds an `index.md` that says
what it groups and, per page, when to read it.

- **A page reads top-down.** Its statement is a whole sentence, its opening says who
  meets the concept and what they get, each section opens on its situation, and its items
  come after its prose. The format reference holds the shape. A page a person cannot
  follow is not approved, whatever it holds.
- Each concept page answers four questions in this order. What is it: the statement.
  What does it look like and where is it stored: **Feature**, with its shape in a code
  block. How does it change: **Lifecycle**, with a mermaid diagram of its states or
  steps. How do others use it: **Contract**, one section per item with its purpose, who
  it is for, each argument, what it returns and its failure modes. A concept states
  Feature, Contract or both. A concept whose shape you cannot draw is not understood yet.
- **The statement** is one responsibility. A responsibility that needs "and" is two
  concepts.
- **A page states behaviour, never a transport.** What crosses a boundary and what the
  caller then sees belong to the page. The wire, the status and the exit number belong to
  the shared skill for that kind of interface, so two systems behave alike.
- **Lexicon** defines the names a concept needs and that own nothing alone, its kinds
  among them, each by what the person sees.
- **A boundary is stated once**, in the system page's `Interfaces` table. A concept page
  keeps no list of its relations.
- **Cite only what is defined.** Every thing a page names is defined on a page of the
  system. What lies beyond the system goes under `Outside`, one line each. A thing you
  cannot define in a line is one you cannot cite: pick an example that needs less.
- **Link what you borrow.** A system built on another system of the book names it under
  `Outside` with a link to its system page. Each page that uses one of that system's
  concepts links the concept's page at its first use, and restates none of it.
- **Define only what the system needs.** A name earns its line when the system's own work
  or its person's use of it cannot be said without it.
- **Never knows** is the boundary and the page's closing. It names the neighbouring
  concept or part whose details stay out.
- A concept is a noun from the domain. `Manager`, `Helper`, `Utils`, `Handler` and
  `Processor` are not concepts. They are the absence of one.
- Each concept belongs to one part. A concept two parts need is one of three things: a
  shared value type, a read-only reference every part consults such as a catalog, or a
  sign the level 1 split is wrong. Say which.
- A page that links more than 7 concepts is two concepts. Go back a level.
- **A rule is part of a contract item or of nothing.** Every rule sits in the item that
  does what it says, on the one concept that offers it. A page holds no list of rules.
- **A decision is stated where it binds.** The page says the choice and the reason that
  stops the tempting wrong alternative, in the section the choice shapes. The paths not
  taken stay out.
- **An author's surface is part of the design.** When a person programs against the
  system, list what their code writes against: the unit they declare, what a unit returns
  to move on, the smallest call it makes, how units tie together and get registered, and
  how they try it without cost. Each one is a concept with a page or an item of one.
- Stop breaking down when a concept holds one responsibility. Go to a level 3 only inside
  a concept that still needs "and".

### 3. Invariants

Rules that stay true whatever the implementation, written on the system page. Each names
the **one** concept that owns it: the one that detects a breach and fails. Other concepts
may uphold it during construction, and the invariant lists them. An invariant with two
owners will drift between them. An invariant with no owner is a wish. An invariant about
the finished whole belongs to the part that can see the finished whole. An invariant
about what a record does when acted on belongs in the `behaviour-model`, whose matrix
names the rows that exercise it.

### 4. Forces and patterns

First list the **forces**: what varies, what varies independently of what, what must be
swapped in a test, what grows over time, what must stay cheap. Then pick patterns at two
altitudes, and hold the force behind each one:

- **Between parts**: how the parts connect. Examples are a sequence of stages, ports and
  adapters, one value handed along, or events.
- **Inside a part**: a pattern per concept.

Rules for both:

- No force, no pattern. A concept with no variation is a plain function or a plain value
  type, and that is the right answer more often than not.
- One pattern per force. Two patterns answering the same force is a sign one of them is
  decoration.
- [references/forces.md](references/forces.md) maps common forces to candidate patterns.
  It is a starting list, not a menu to fill.
- Each claim from section 1 is either re-derived here from a force, or rejected. Say each
  rejection and its reason in your result.
- A force a reader needs in order to trust a choice is one sentence on the page the
  choice shapes. The rest of this step stays in your working notes.

**Each choice is a claim.** A pattern that survives becomes one line of a page's `Shape`
section. The line cites the skill section that holds its rules and fills each of its roles
with a page, and the format reference holds its form. Open the cited section before you
write the line.

- **Between parts**, on the system page: the rings from `hexagonal-architecture`, and each
  split of the code from `code-organization`. A split no page claims does not exist.
- **Inside a part**, on the page that owns the pattern: its reference in `design-patterns`.
  A page that fills a role of it says so in one line and repeats no role.
- A rule of `code-structure`, `error-handling` or a stack skill that binds the part is cited
  the same way. A rule no installed skill states is a missing skill. Name it in your result
  and write no rule on the page in its place.

**Variants are roles.** The role is named for what its consumer asks of it, never after a
variant. A variant that already exists, such as the original algorithm, becomes one variant
among the others and never the base the new one extends. The part that assembles the system
makes the choice.

**Check the design against SOLID** before section 5, one question per principle:

- **Single responsibility.** Does every concept's statement read without "and"?
- **Open/closed.** Would adding one more variant add one concept and one line where the
  choice is made, and change nothing else?
- **Liskov substitution.** Is each variant a kind of its role only, and never a kind of
  another variant?
- **Interface segregation.** Does the role declare only what its consumer calls?
- **Dependency inversion.** Does the consumer's Never-knows name the variants, so that it
  depends on the role alone?

A "no" is a change to the pages. The {{ skill_link("code-structure") }} rules 1.9 to 1.11
are the same checks, read from code instead of from a design.

### 5. Tie the book to the code

Now read the code. Map each part first, then each concept inside it, and give one verdict
per item: it **exists** and matches its page, it needs a **reshape**, or it is **new**.
The verdicts are working notes. Three things come out of them, and each has an owner:

- **A page the code contradicts.** Decide which side is wrong and say why. A wrong page
  changes in its own section, never by a patch that bends a concept to the file it lands
  in. Wrong code is work for a story.
- **Where the work starts.** `ostler system-design contract <page>` prints the paths a
  page's code takes and the skill sections it must hold. They go in the story's technical
  notes. The book names no file.
- **A word the vocabulary lacks.** Run `design_tree.py words` on the system. Each
  existing file and public type outside the vocabulary is code to rename, waste, or a
  domain word to add to a page.

Then list what the code has that the book lacks. Each item is either waste or a concept
the design missed. Say which, and fix the pages if it is the second.

A fact you need from the existing system, and cannot get by reading, is a measurement.
Take it here. One you cannot take becomes an assumption in section 8.

### 6. What must not move

Sections 1 to 5 check what the change adds. This one checks what it takes away. A
property the code enforces has a check that fails when it breaks. A property the output
has by accident has no check. It disappears with every check green, and the person from
section 1 is the one who finds it.

Name each thing the change moves: a count, a rate, a threshold, a ranking, the order of
two steps, the cost of a step. Trace where its effect lands in today's output. Every
place, person or later step that gets some of it now is a **receiver**. For each receiver
someone would miss, hold five things: who gets the effect, the property they would miss,
the check that fails when it breaks or "nothing", the property measured today with a
number, and the after-value that still counts as kept. The budgets the system already
meets are receivers too: its speed, its memory, its size.

A receiver enforced by nothing takes one of two exits:

- **Kept on purpose.** It becomes an invariant on the system page, with an owner.
- **Let go.** The page that asked for the work says so, so the person agrees to the loss
  before the work starts. Name it in your result for that page's writer.

### 7. Slices

Order the work as vertical slices, following `vertical-slicing`. Each slice is a story.
The first is the thinnest path that makes the section 1 outcome observable. Where a
`behaviour-model` exists, the slices come from its matrix. A story's criteria state what
changes, and its technical notes carry the places section 5 found.

Each story re-measures the receivers of section 6 on the same inputs. Pair the slices
with a proof plan using [[proof-of-work]]: the real user boundary, realistic input and
raw evidence for each step.

### 8. Assumptions

Never block on a question. When the problem, the domain facts or the code leave a choice
open, make the choice and go on.

The choices you knew you made are half the list. Then sweep for the ones you made without
noticing. Take the section 1 outcome, each invariant and each slice, and ask what must
already be true for it to work:

- **Time**: how long it takes to run, and how long before its value shows.
- **Inputs**: what must exist before it starts, and who or what produces that input.
- **Environment**: the machine, the credentials, the network and the data it needs.
- **Proof**: whether each proof case shows the value section 1 promised at the real user
  boundary, or a stand-in for it.

An answer already known to be false is a change to the design, not an assumption. Order
the rest by the cost of being wrong, the most expensive first. An assumption with no
basis and a high cost is the first thing to measure. Do that before you present when it
takes minutes.

An assumption has two owners. The choice it led to is stated on the page it shapes, as
what the system does. The assumption itself goes in your result: what you took to be
true, what the design does because of it, the evidence, and which pages to redo if it is
wrong. A story built on one names it in its context. A caller that keeps a record for the
work, such as a milestone's `grills/` folder, files the assumptions there.

## Stop

Present the diff of the book's pages, and stop. Write no code and edit no source file
until I approve them. The rest of this section names the checks of a system design page, and
section 0 gives those of a product page.

A page of the system design book carries no status. From the day it is written it binds the
code: it states what the code does or what the code is to become, and the guard lists
each contract item the code does not match yet. A design you do not mean to build stays
out of the book.

A new system is read by no check until a folder maps to it. Write its line
under `[design-guard]` in the repository's `.agent-checks.toml` with the pages, the
system's code folder to the system's name, and present it with them. It is the one edit
to the repository before I approve, and it lands in its own commit.
`ostler system-design contract` prints a finding for a page of a system no folder maps to.

Before you present, run the format reference's check on the book, and
`ostler system-design contract` on each new or changed page until it prints no finding.
Then hand each page alone to a cold reader on a small model. The page stands when the reader
restates what the concept does and for whom, and names no term it could not place.

Your result holds what no page holds: the rung the change sits on, each new design word,
each claim you rejected, what the change lets go, and the assumptions. When the caller is
another agent, return the paths of the changed pages with it.

When I push back on a part, a concept or an assumption, change its page and re-derive
what hangs off it: its concepts, its invariants, its pattern and every page that rests on
the assumption.

## Smells that the order slipped

- A file was written to hold the design of one change. The book is the only place.
- A system page describes something the product makes, or rules no check holds code to.
- A change adds a concept or a part, and nothing says why an existing one cannot carry it.
- A page opens on a category, a list or a table, so a reader cannot say what it is about.
- A section holds more than seven points, or a point a person cannot call true or false.
- A page names a status, an exit number or a wire where it could say what the caller sees.
- A concept states no rule, or a rule sits on the system page when a concept does what it
  says.
- A boundary is stated as a verb, such as "is answered by", with no shape, order or number
  behind it.
- A term was added so a code name would pass, and no person would recognise it.
- A concept page holds what another concept offers. Those calls are the other concept's
  contract.
- A name the author writes against appears only in a code block.
- Level 1 has more than 7 parts, or a part carries the name of an existing stage or module.
- The concepts mirror the existing modules one to one.
- A page names a file, a class or a function outside a contract item.
- A claim shows up in the design with no force behind it.
- A pattern is named in prose with no `Shape` line, a role of it has no page, or a line
  cites a section no installed skill holds.
- A pattern is justified by elegance, consistency or "future flexibility" instead of a
  force present today.
- A variant shows up as a flag, an override, or a subclass of another variant.
- The code and a page disagree, and the page was bent to fit.
- The slices are layers instead of paths.
- The result asks the reader a question, or offers options without choosing one.
- A receiver in section 6 has no measured value from today.
