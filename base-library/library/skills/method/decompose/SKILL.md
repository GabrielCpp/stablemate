---
name: decompose
description: "Load when asked to design something, to 'suggest how to' build it, told 'we need a mechanism to', before a feature, module, cross-module change or second way to do something, or when a fix needs a new file or class. Keeps each system's standing design and fits every change into it top-down."
argument-hint: "[the problem to decompose]"
tags: [design, planning]
---

# Decompose

Design this top-down before touching any code:

$ARGUMENTS

A system grows bottom-up when each change is designed alone. Every request gets a clean note,
the note is fitted to the system as it stands, and the whole was never designed. So this skill
keeps two things:

- **The system design tree**: one page per system and one page per concept, linked so a
  reader starts at the system and goes one level deeper per link. The system page says how
  the system works. Each concept page states its interface contract and the rules it owns:
  what a person sees it do, which the manuals' routes link. It is the whole, kept
  current, and it names no file. Its names are the only words the code may name things with.
  [references/system-design-format.md](references/system-design-format.md) holds its format,
  and the two-reader test that says when a page is precise enough to build from. Run that
  test before you present a new or changed system page.
- **The change note**: one per request, the diff to the system design and the plan to build it.

The `design-guard` stop hook holds code to the tree. A new file or a public type named with a
word its system lacks, and a contract item the code no longer matches, send the session back.

## 0. Find the system design

Run `ostler path manual <slug>` from the code repository. Its product folder holds
`manuals/` and `system-design/`. The `[design-guard]` table of the repository's
`.agent-checks.toml` maps the folders this change touches to their systems. Read the system
page, follow its links to the concepts the change touches, and read the manuals in the
system's `manuals/` folder.

- **No system page.** Write one, top-down, from sections 1 to 4 below. Move the system's manuals from the product's `manuals/` into
  `system-design/<system>/manuals/`, and turn their links to the rules' pages.
- **A system page exists.** The request is a change to it. Section 2 starts from its
  concepts, and the change note records the diff.

The manuals come first. A behaviour a person meets is a route and a rule before it is a
concept, and [[manual-first]] writes them. A rule starts on the system page and moves to the
concept that does what it says. A concept that owns no rule has no person behind it.

Done when: you named the pages you will edit or the new ones, and the manuals whose routes
link their rules.

## The order is the rule

Sections 1 to 4 come from the problem, the manuals, the system design and facts about the
domain. Section 5 is the first place the code may enter.

Before section 5 you may read:

- The problem statement or the request.
- The manuals and the system design. They are the decided whole, written for this step.
- **Domain facts**: how the game, the business, the protocol or the file format works, and
  measurements about it. A domain fact stays true whatever the system looks like.

Before section 5 you may not read the code or anything else that describes how it is built:
source files, tests, architecture notes, plans, roadmaps, as-built specs, `AGENTS.md` module
lists and memories about the design. Judge a document by its purpose, not by whether a
module name appears in it. Instructions already in your context count too: do not name a
part or a concept after something they list. You cannot unsee what loaded on its own.
Disclose it at the top of the note and go on. Any design decision it carried becomes a claim
in section 1b.

### When the input is a solution

An as-built spec, a design doc or a request like "rebuild X" hands you someone's answer.
Sort each statement into one of three kinds: a domain fact, a requirement, or a design
decision. The facts and requirements become section 1. Each design decision becomes a
**claim** in section 1b: an order of stages, an algorithm, a data structure, a rule. The
design does not inherit a claim. Section 4 either re-derives it from a force or rejects it.

## Fit before you add

A change to a system that has a design climbs down this ladder and stops at the first rung
that carries it:

1. **An instance of a concept.** The behaviour is one more case of what a concept already
   owns: one more step, one more check, one more finding. The system design does not change.
2. **A wider concept.** A concept's statement grows to cover it, still without "and". Its
   page changes, and its Rules gain the new rule.
3. **A new word or kind** on the concept that owns the case.
4. **A new concept** page, linked from the pages that use it.
5. **A new system.**

A name the code needs and the vocabulary lacks is a question for this ladder. Name the code
after the concept that owns the work, or climb. A word earns its line only as a domain word a
person would recognise, defined by what they see of it.

Each rung below the first names, in the change note, why the rung above cannot carry it. A
patch that ties one concept to another, such as a flag one reads from the other or a lap
that exists for one case, is a missing rung 1 or 2: find the concept that owns the case.

Rungs 3 to 5 change the whole the operator approved. Present the new pages and words and
stop. An unattended caller writes the rows, names each in its result under
`New design words`, and goes on. The hook asks for the same heading.

Done when: the change sits on one rung, and the note names why each rung above it failed.

## The note

Write the change note to the path `ostler path design <slug>` prints unless the caller or the
repo's `AGENTS.md` names another home. Sections 2, 3 and 4 land in the system design itself.
The change note carries their diff: each row added, changed or removed, with the rung it sits
on. The note has these sections, in this order.

### 1. Problem

- Who feels this, and what do they experience today? One or two sentences in the domain's
  words. No module, class or file names.
- What does done look like to that person? Name something observable, with a number where
  the domain gives one.
- What is out of scope? List the neighbouring problems this note does not solve.
- When a person meets the result, write their manual here with [[manual-first]]. Each rule
  its routes link is one the design must hold and one the person must learn.

### 1b. Claims

When the input is a solution, or when design decisions reached you through context that
loaded on its own. One line per claim, numbered, in the source's words, with the source
named.

### 2. Parts and concepts

Work in levels. Finish level 1 before you write level 2.

With a system design, start from its parts and concepts, and climb down the ladder from
"Fit before you add". The levels below are how a first design is written, and how a new part
or concept is shaped.

**Level 1: how it works.** Name every person the system serves first, such as the operator
who runs it and the author who programs it. Each one reaches their use cases from the system
page. Write the system page, and keep it to one screen. It opens with a
mermaid diagram of the parts and what passes between them. `## Parts` lists the parts, one
line each, linking its page: a part is a large responsibility a domain expert would
recognise without seeing any code. For a compiler, the parts are reading the source,
checking its meaning and emitting the target. `## How it works` gives the normal path in 3
to 7 numbered steps, each linking the part that acts. Then a table maps each use case of the
manual to what moves inside and the page that explains it. The detail of each mechanism
lives on that page, never here. A part is a responsibility, not a stage.

Test the split before going on:

- You can explain it to the user in one paragraph with no technical vocabulary.
- Two different code bases could both fit it.
- No part is named after a stage, module or step of an existing implementation.

**Level 2: concepts.** Give each part its page, and each concept the part needs a page beside
it, linked from the page that uses it. A concept is an idea the person meets, never a code
package, so no concept page holds a folder of its own and the links carry the hierarchy. A
system of more than seven concepts sorts their pages into group folders, each named under
the system page's `## Parts`, so the person reads a handful of groups before any page. Every
folder, the system's and each group's, holds an `index.md` that says what it groups and, per
page, when to read it.

- Each concept page answers four questions in this order. What is it: the statement. What
  does it look like and where is it stored: **Feature**, with its shape in a code block, such
  as the file's fields or the method's signature. How does it change: **Lifecycle**, with a
  mermaid diagram of its states or steps. How do others use it: **Contract**, one section
  per item with its purpose, who it is for, each argument, what it returns and its
  **failure modes**: what goes wrong and what the caller then sees. A concept states Feature, Contract or both. A
  concept whose shape you cannot draw is not understood yet.
- **The statement** is one responsibility. A responsibility that needs "and" is two concepts.
- **Lexicon** defines the names a concept needs and that own nothing alone, its kinds among
  them, each by what the person sees.
- **A boundary is stated once**, in the system page's `Interfaces` table. A concept page
  keeps no list of its relations.
- **Cite only what is defined.** Every thing a page names, a command, a tool, a state, a
  workflow used as an example, is defined on a page of the system. What lies beyond the
  system goes under `Outside`, one line each. A thing you cannot define in a line is one you
  cannot cite: pick an example that needs less.
- **Link what you borrow.** A system built on another system of the tree names it under
  `Outside` with a link to its system page. Each page that uses one of that system's
  concepts, a work list or a gate, links the concept's page at its first use. The reader
  then reaches the definition in one step, and the page restates none of it.
- **Define only what the system needs.** A name earns its line when the system's own work or
  its person's use of it cannot be said without it. A role that never acts on the system, a
  word only one example needs, or a second name for a value already named, is cut.
- **Never knows** is the boundary. It names the neighbouring concept or part whose details
  stay out.
- A concept is a noun from the domain. `Manager`, `Helper`, `Utils`, `Handler` and
  `Processor` are not concepts. They are the absence of one.
- Each concept belongs to one part. A concept two parts need is one of three things: a
  shared value type, a read-only reference every part consults such as a catalog, or a
  sign the level 1 split is wrong. Say which.
- A page that links more than 7 concepts is two concepts. Go back a level.
- **A rule is part of a contract item or of nothing.** Every rule sits in the item that does
  what it says, on the one concept that offers it. A page holds no list of rules.
- **An author's surface is part of the design.** When a person programs against the system,
  such as a workflow author on an engine, list what their code writes against: the unit they
  declare, what a unit returns to move on, the smallest call it makes, how units tie together
  and get registered, and how they try it without cost. Each one is a concept with a page or
  an operation of one, owned by the concept that offers it. A use case of that person starts
  from what they write, not from a command they run.
- Stop breaking down when a concept holds one responsibility. Go to a level 3 only inside a
  concept that still needs "and".

### 3. Invariants

Rules that stay true whatever the implementation. Each names the **one** concept that owns
it: the one that detects a breach and fails. Other concepts may uphold it during
construction, and the invariant lists them. An invariant with two owners will drift between
them. An invariant with no owner is a wish. An invariant about the finished whole
belongs to the part that can see the finished whole. An invariant about what a record does
when acted on belongs in the `behaviour-model`, whose matrix names the rows that exercise it.

### 4. Forces and patterns

First list the **forces**: what varies, what varies independently of what, what must be
swapped in a test, what grows over time, what must stay cheap. Then pick patterns at two
altitudes, and cite the force behind each one:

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
- Each claim from section 1b is either re-derived here from a force, or listed as rejected
  with the reason.
- Open lookups go here: each is a fact you need from the existing system, and the decision
  that waits on it. A lookup may need a run or a measurement, not only a read.

**Variants are roles.** When a force says one behaviour has two or more interchangeable
variants, the design names three kinds of concept in section 2. The **role** is named for what
its consumer asks of it, not after any variant. Each **variant** is its own concept that owns
one way of doing it. The **choice** of variant belongs to the part that assembles the system. A
variant that already exists, such as the original algorithm, becomes one variant among the
others. It is never the base the new one extends.

**Check the design against SOLID** before section 5, one question per principle:

- **Single responsibility.** Does every concept's statement read without "and"?
- **Open/closed.** Would adding one more variant add one concept and one line where the choice
  is made, and change nothing else?
- **Liskov substitution.** Is each variant a kind of its role only, and never a kind of another
  variant?
- **Interface segregation.** Does the role declare only what its consumer calls?
- **Dependency inversion.** Does the consumer's Never-knows name the variants, so that it depends
  on the role alone?

A "no" is a change to section 2, not a note. The
{{ skill_link("code-structure") }} rules
1.9 to 1.11 are the same checks, read from code instead of from a design.

### 5. Mapping onto the existing system

Now read the code and the documents that describe it. Map each part first, then each
concept inside it. Give one verdict per item:

- **Exists**: where it lives, and confirmation that its owns and never-knows match.
- **Reshape**: where it lives, and the mismatch.
- **New**: where it will live, following the repo's placement rules.

Map each code folder to its system in the `[design-guard]` table of `.agent-checks.toml`. Run
`design_tree.py words` on the system, and list each existing file and public type the
vocabulary lacks. Each one is code to rename, waste, or a domain word to add to a page.

Then list what the existing system has that the design lacks. Each item is either waste or a
concept the design missed. Say which, and fix the design if it is the second.

A mismatch is a finding. Cite the file and line that shows it. Decide which side is wrong,
the design or the code, and say why. Never bend a concept to fit the file it lands in
without saying so. For each claim from section 1b, say whether the existing system follows
it and whether the design does. When the mapping shows the repo's structure is wrong beyond
this problem, record it as an assumption in section 7: the structure stays for this change,
and `target-architecture` owns the fix.

Resolve the open lookups from section 4 here. A lookup you cannot resolve becomes an
assumption in section 7. When a lookup or a mismatch changes a part, a
concept or a pattern, go back and change it in its own section. Do not patch the design in
section 5. Open section 5 with a short revision log instead: one line per change, naming the
section and item that changed and the finding that changed it. The changed item keeps its
earlier verdict and marks it revised, with a pointer to its log line.

### 5b. What must not move

Sections 1 to 5 check what the change adds. This section checks what it takes away. A
property the code enforces has a check that fails when it breaks. A property the output has
by accident has no check. It disappears with every check green, and the person from section
1 is the one who finds it.

Name each thing the change moves: a count, a rate, a threshold, a ranking, the order of two
steps, the cost of a step. Trace where its effect lands in today's output. Every place,
person or later step that gets some of it now is a **receiver**. Keep each receiver someone
would miss if it changed, one row each:

| Receiver | Gets today | Enforced by | Before | Holds when |
|---|---|---|---|---|

- **Receiver**: who or what gets the effect, in the domain's words.
- **Gets today**: the property they would miss, stated so it can be observed.
- **Enforced by**: the check that fails when it breaks, or "nothing".
- **Before**: the property measured on today's output, on the inputs the slices verify on,
  with a number. A value you did not measure is an assumption in section 7.
- **Holds when**: the after-value that still counts as kept.

The budgets the system already meets are receivers too: its speed, its memory, its size,
and any target the person set in an earlier change. The change spends some of each.

A row enforced by nothing takes one of two exits. The design keeps it on purpose, and the
row becomes an invariant in section 3 with an owner. Or the design lets it go, and section 1
lists the loss as out of scope so the person agrees to it before the work starts. Each exit
is a change to its own section, logged at the top of section 5.

### 6. Slices

Order the work as vertical slices, following `vertical-slicing`. The first slice is the
thinnest path that makes the section 1 outcome observable. Where a `behaviour-model` exists,
the slices come from its matrix, and a slice whose cells are all open waits. Each slice names the parts and
concepts it touches and its done-when.

Every done-when re-measures each row of section 5b on the same inputs and states its before
and after values. A row outside its holds-when fails the slice, even when the slice's own
target holds.

Pair the slices with a **Proof plan** using [[proof-of-work]]. Each slice's done-when names the
real user boundary, realistic input and raw evidence that proves its step, and the finished
whole carries the locked proof cases for section 1, failure paths and section 5b. Declare any
environment-bound Human check here before coding starts.

### 7. Assumptions

Never block on a question. When the problem, the domain facts or the code leave a choice
open, make the choice, record the assumption behind it here, and go on. Cite it where it
applies in the note as `(A3)`.

The choices you knew you made are half the list. Then sweep for the ones you made without
noticing. Take the section 1 outcome, each invariant and each slice's done-when, and ask
what must already be true for it to work:

- **Time**: how long it takes to run, and how long before its value shows. A design that
  shows value in minutes assumes the work finishes in minutes.
- **Inputs**: what must exist before it starts, and who or what produces that input.
- **Environment**: the machine, the credentials, the network and the data it needs.
- **Proof**: whether each case in the [[proof-of-work]] plan shows the value section 1
  promised at the real user boundary, or a stand-in for it.

Each answer the problem or the code does not state becomes a numbered assumption. An answer
already known to be false is a change to the design, not an assumption. Test each one
against the person from section 1: would they agree it is true on first reading?

Number the assumptions and order them by the cost of being wrong, the most expensive first.
Each gives:

- **Assumption**: what you took to be true, stated as a fact about the problem, the domain
  or the code.
- **Decided**: what the design does because of it.
- **Basis**: the evidence behind it, such as a number, a file and line, or the problem's own
  words. Write "none" when it is a guess.
- **If wrong**: the items to re-derive, by section and name.

An assumption with no basis and a high cost of being wrong is the first thing to measure or
look up. Do that before writing the note when it takes minutes.

## Stop

Present the system design's diff and the change note, and stop. Write no code and edit no
source file until I approve them. A page carries no status. From the day it is written it
binds the code: it states what the code does or what the code is to become, and the guard
lists each contract item the code does not match yet. A design you do not mean to build stays
out of the tree, in the change note.
If plan mode is on, the note is the plan. When the caller is another agent, return both paths,
the rung the change sits on, any new concept or part, section 5b and section 7, plus anything
else the caller asked for.

When I push back on a part, a concept or an assumption, change its section and re-derive
what hangs off it: its concepts, its invariants, its pattern, its mapping, and every item
that cites the assumption. A change patched only into the
mapping leaves the design and the code disagreeing on paper before a line is written.

## Smells that the order slipped

- A change adds a concept or a part, and the note never says why an existing one cannot
  carry it.
- A concept owns no rule, or a rule sits on the system page when a concept does what it says.
- A boundary is stated as a verb, such as "is answered by", with no shape, order or number
  behind it. A reader then knows two parts talk and not what crosses.
- A term was added so a code name would pass, and no person would recognise it.
- The change note describes the change and the system design did not move.
- A concept page holds what another concept offers, such as a page for the calls a workflow's
  state makes. Those calls are the other concept's contract.
- A name the author writes against appears only in a code block: a return type, a decorator,
  a base class or a registration call. Each one is a term or an operation of some page.

- Level 1 has more than 7 parts, or a part carries the name of an existing stage or module.
- The concepts mirror the existing modules one to one.
- Section 2 names a file, a class or a function.
- A claim from section 1b shows up in the design with no force behind it.
- A pattern is justified by elegance, consistency or "future flexibility" instead of a
  force present today.
- A variant shows up as a flag, an override, or a subclass of another variant, instead of as
  its own concept behind a role.
- The role carries the name of one of its variants.
- Section 5 has no mismatch at all on a problem that crosses two modules.
- The slices are layers ("models first, then the step, then the CLI") instead of paths.
- The note asks the reader a question, or offers options without choosing one.
- A choice in the design has no basis in the problem, the domain or the code, and no
  assumption in section 7.
- A done-when, a demo or a first run depends on a duration, an input or an environment that
  no assumption in section 7 names.
- Section 5b is empty on a change that moves a count, a rate, a threshold or an order.
- A row in section 5b has no measured before-value.
- A done-when measures only the slice's own target.
- A slice's done-when rests on unit or integration tests instead of user-boundary proof.
