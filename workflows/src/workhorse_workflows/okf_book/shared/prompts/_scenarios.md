## The manuals' use cases

The manuals under `systems/<system>/manuals/` beside the books say what a person is promised.
Each use case of a manual is one scenario in `proving/scenarios.py` of the book that holds the
repository's pages. The flow drafts each scenario from the manual with this command, and you may
run it yourself first:

```
{% for module in modules %}
python -m ostler.book scenarios {{ module }} --write
{% endfor %}
```

Fill each drafted scenario from the manual and the names of the book's elements:

- Under each quoted step, do what the step says. Then assert what the step says the person sees.
- On a page, read `answer.seen`, which is what the page shows: `.rows`, `.text`, `.has(role, name)`
  and `.value(role, name)`. `answer.events` and its like are the server's answer behind the page.
- `yield turned(flag, actor)` turns a feature flag on for one person.
- Where the page orders or trims rows otherwise than the server gave them, the book's `Shows` says so
  with plain text for `rows`, such as `rows="some"`.
- A step that leaves something out needs a neighbour to leave out. Make the one most easily taken for
  the thing asked for: the same start with another ending, the next id, one over the limit. A thing
  with nothing in common with it passes on an app that matches too much.
- The numbers, the order and the time limits come from the step's own words. Where the code says
  another number, the manual's number stays in the scenario.
- A step the app has no way to do is `step("<the step>", missing="<what the app lacks>")`.
- A step that a page of an open milestone promises is
  `step("<the step>", due="products/<product>/milestones/<slug>")`. Name the milestone only when one
  of its pages states the behaviour. With no such page, the step is a bug and takes `missing` or an
  assert.

The manual is the source of truth of a scenario, and the code is not. A play prints a step the app
does not do as a `Bug` finding. Check that the scenario does what the step says. When it does, the
finding is right: leave the scenario red, leave the manual as it is, and go on. The flow
reports each bug to the operator. Never loosen an assert, a wait or a step to make a scenario pass, one
that stands already included. No decision and no promise of the book accepts what a manual forbids.
Any other finding is a fault of the book, and you repair it. One scenario may give both.
