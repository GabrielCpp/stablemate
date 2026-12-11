---
name: contract-writing
description: "Load before writing or reviewing a page a person approves: a story, a milestone, a design page, a specification. Load when a page reads as a flat list, carries implementation detail, or has titles a reader cannot place. Sorts each claim to its layer, shapes the page, and runs the check that refuses it."
tags: [docs, design, review]
---

# Write a page a person can approve

A person approves a page they can follow. That reader has no context, cannot verify a
claim, and reads the page once. A page serves them when it states a problem and a
contract, and nothing else. The method has four steps: name the reader, sort each claim
to its layer, shape the page, and check it.

## 1. Name the reader and the decision

Write one sentence in your notes: who approves this page, and what they decide once
they have read it. Every later choice is judged against that sentence. It stays off the
page. Step 4 compares a reader's account against it.

## 2. Sort each claim to its layer

List what you intend to say, one claim per line. Then give each claim one layer. The
layer decides where the claim lives.

| Layer | What it holds | Where it lives |
|---|---|---|
| Problem | who is in what situation today, and what it costs them | this page, in the opening |
| Contract | what changes for a person once the work is done | this page, as a point |
| Behaviour | how the product behaves, case by case, whatever work is under way | the design page or the book of the service. This page links it. |
| Decision | a choice between alternatives, with its reason | the design page that owns the subject. This page links it. |
| Mechanic | how a tool, a protocol, a format or a library carries the contract | the shared skill for that tool or protocol |
| Standing rule | what any careful build of any feature does | the shared skill for that kind of work |
| Proof | a test, a measurement or a capture that shows the work is done | with the work, beside its tests |
| Pointer | where in the code the work starts | the Pointers section, last on the page |

**The delta test tells a story from the design.** A story says what changes. The design
and the book say what is. A sentence that stays true a year after the work ships
describes the product, so it lives in the design or the book. The cases of a screen are
behaviour: who is left out, what a wait shows, what a failure shows. The story states
the change in one line and links them.

**The swap test tells a contract from a mechanic.** Replace the mechanism with another
one that gives the person the same result. A claim that stays true is contract. A claim
that turns false or loses its meaning is a mechanic. "The person sees why the save
failed and can try again" survives a change of protocol. A status number does not.

**An observation needs no access to the code.** The person uses or runs the product
through its own screens and messages. What only a test, a log or a debugger shows is
not an observation. A number stays when the person can count it or time it by
watching. A number only a machine reads is a mechanic or a proof.

**The any-feature test tells a standing rule from a contract.** Remove the feature's
name from the claim. A claim that still holds for every feature built with care is a
standing rule: typed text is treated as text, a row is listed once, a secret stays out
of a log, the other tests stay green. The page states what is particular to this
subject. A case that arises from how the thing is built, and not from what the person
wants, is never a point.

**The link test tells a contract from a decision.** A point restates what a linked page
already decided, in the words of this page's situation. A point that no page backs is a
new decision, and the reader must know that they are the first to judge it.

Five cases need a move before you write:

- **Behaviour the design and the book do not hold.** Write it there first, then link
  it. When that page is not yours to edit, report the gap as a list beside the story.
  The story never carries it. A story has no `New decisions` part. Its Context names
  each choice no page holds yet, one sentence each, so the reader knows they judge it
  first.
- **A decision no design page holds.** Write it on the design page first, then link
  it. When the design page is not yours to edit, put the decision in a part titled
  `New decisions`, as one point with its reason. That part is what the reader
  approves for the first time. Every other part links the page that backs it.
- **A design page.** Its points are the decisions themselves. It links down to the
  pages that detail each one, where a contract page links up.
- **A mechanic no shared skill holds.** Report the missing skill. The page still
  leaves the mechanic out, because every project that meets the same tool needs the
  same answer.
- **A page whose subject is a mechanism.** State what a person gains and what stays
  the same for them. The mechanism takes one line in Pointers. When no person
  observes any change, the page is an engineering task. Say so in its first
  paragraph. Its criteria state what must be done, in plain words, and what the
  person who asked for it can then watch. Never build a criterion out of what a test
  can count.

Done when every claim has a layer, and every behaviour, decision and mechanic has a
named home.

## 3. Shape the page

The kind of page decides its shape. A story has three parts. Every other page
discloses in layers.

### A story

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
  Each line states a change: what is new, or what must be done. A line that says
  what stays the same is no criterion, so leave it out.
- **Technical notes.** List lines only. Each is a place in the code and what starts
  there. No rule lives there.

The title follows the rule below. The story stays under 350 words above its notes.

### Every other page

Each layer lets the reader stop and still hold a true, smaller account.

- **Title.** Name the subject and what happens to it, in two words or more. A reader
  who sees the title alone can say what it is about and whose it is. A lone category
  word fails: `Access` says nothing, `Who can open a project` says the subject.
  Write it as a sentence a stranger can parse. A label from a screen goes in double
  quotes, or the sentence does without it: `"Add existing" finds an issue past the
  first 1,000`, or `An issue can be found past the first 1,000`.
- **Opening.** One paragraph under the title, one claim per sentence. It says who
  meets what today and what they get. Its last sentence names the subjects the page
  covers, in the words of the part titles. It leaves the closing unnamed.
- **Parts.** At most seven. Each part has a title held to the same rule as the page
  title. Each opens with a paragraph that sets the situation: who, where, and at what
  moment. That paragraph links the page that backs what the part states.
- **Points.** At most seven in a part. A point is one sentence of at most thirty
  words. It states one thing a person watching the product can call true or false.
- **Terms.** Say a product term in plain words where it first appears, or link the
  page that defines it. A term used once gives way to its description.
  A label a person reads on a screen goes in double quotes each time.
- **Closing.** The last part is a paragraph with no list. It restates the main point
  and names what the page leaves out.
- **Pointers.** A last section titled `Pointers`, when the reader of the code needs a
  start. Each line is a place and what starts there. No rule lives there.

**Coverage belongs to the tree. The limit belongs to the page.** A subject with more
than seven parts, or a part with more than seven points, becomes a parent page and
child pages. Never drop a case to fit and never raise a limit to cover.

- **A parent can be approved alone.** Each of its parts states the main point of one
  child in full, then links it. The child holds the cases. A part that says only
  where the detail lives gives the reader nothing to approve.
- **A parent says how its children connect.** One part walks the path a person's
  action takes across them, in order: what each child hands to the next.
- **A unit of work has no children.** When a page that describes one unit of work
  outgrows the limits, the unit is too large. Split the work into two units, each
  with its own page. Each page stands alone and may link its sibling.

**Thin is the other failure.** A title or an intro that names a category leaves the
reader to guess the subject. Write the sentence the reader would say to a colleague:
who does what to what.

## 4. Check, then hand it to a cold reader

Run [scripts/check_page.py](scripts/check_page.py), the check that ships beside this skill:

```bash
python3 <this skill's dir>/scripts/check_page.py <page>
```

It exits non-zero and names each line it refuses. It refuses a one-word title, a part
with no opening paragraph, more than seven parts or points, a point over thirty words,
a part that links no page, a link that leads nowhere, a page over 900 words of prose
above Pointers, and any
mechanic above Pointers: a code span, a file name, an identifier, a protocol name, a
status number, a machine timing. The `New decisions` part needs no link. It reads a
page with a `Context` or an `Acceptance criteria` part as a story, and refuses any
other part, a list in Context, a Context with no link, more than seven criteria, and
a criterion that says what stays the same.
Its limits and refusals sit in [scripts/page_rules.py](scripts/page_rules.py).

Fix the page, never the check. A finding names where the content goes.

The check cannot see a term the reader does not know. So hand the page alone to a cold
reader: a subagent on a small model, with no other file and no word from you. Ask four
things. What changes, and for whom, in two sentences. Which titles or terms it could
not place. What it would be approving, and whether it could approve without opening a
link. Which sentence was hardest to follow.

Done when the check exits 0, the reader's two sentences match the sentence from step
1, its list of unplaced terms is empty, and it could approve without opening a link.
