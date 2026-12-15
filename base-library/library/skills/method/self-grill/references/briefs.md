# Briefs of the swarm

Each brief opens the same way, because each seat reads only what is written for it:

```text
You are checking a product you have never seen. Read the file named below and the files it
names. Open nothing else and run no command.

Brief: {path}
```

The brief file carries what the seat lists, and nothing of the conductor's reasoning, the
earlier rounds or the other seats' answers.

## Graph section of the tracer

Add this to the screen trace brief, after its rows and groups:

```text
Then write the links that do not pass through a screen:
- rule | use cases that cite it      (NONE when no use case does)
- use case | rules its route cites   (NONE when its route cites none)
- journey | screens it crosses       (NONE when a screen it names is not drawn)
- record.field | action that writes it | screens that show it
Return them after the groups, then a line `open: <count>` that counts every NONE and every group.
```

## Travellers

The file carries the manual's introduction, then each page that any tested route links to, with
its records, its rules and its terms. After them come the use cases, each with its whole title
and without its route. Build the list of pages from the links of the routes, because a page left
out reads as a gap in the manual.

## Challenger

The file carries the delta, the item graph with its open links, and the pages the items live on.

```text
Each open link joins two items of the graph. For each one, ask the question that settles it,
in this form:

Q<n>. <link> : <the question, with the options when there are distinct ones>
-> <your recommendation, and the one-line reason>

Name each item the way its page or mockup names it, never by a code of the graph, because the
answerer never sees the graph. Ask only about the open links. Ask a question that depends on
another open question in a later round, and say so on one line. Return the questions, then
`asked: <count>`.
```

## Answerer

The file carries the questions without their recommendations, and the pages.

```text
Answer each question from the pages alone. For each one write:

Q<n> answered: "<the exact words of the page>" (<page>)
Q<n> conflict: "<words>" (<page>) against "<words>" (<page>)
Q<n> silent: <what the pages would need to say>

Quote, never paraphrase. A page you only infer from is silent.
```

## Arbiter

The file carries the project's purpose, the person and the scenario from the frame, one
conflict with both quotes, and the two pages whole.

```text
Two pages of one design disagree. Decide which holds for the person below.

Return:
holds: <page> | owner
because: <the person's task or the purpose line it rests on>
change: <the words the losing page takes>

Write owner only when the answer turns on a preference or a purpose neither page nor the
purpose states, and then add `recommend:` with the side you would take.
```
