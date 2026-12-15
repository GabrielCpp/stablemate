# Screen trace

A screen fails its person in two ways the designer cannot see. It offers a control nobody
asked for, because the designer filled a blank with a habit. It shows a value nobody stores,
or stores it under another name, because the designer drew the screen before the data. The
designer reads both as filled. A fresh reader with only the pages finds them.

The trace ties every element of every changed screen to two things: the rule of the manual it
serves, and the stored field it reads or writes. An element with no rule is an unasked feature.
An element with no field is a screen the design cannot build.

## The brief

Start one fresh subagent on the smallest model available. In Claude Code that is the Agent tool
with `model: haiku`. Write the brief to one file in the scratchpad and tell the reader to read
that file and the mockups it names, and open nothing else. The brief carries:

- the manual's numbered rules,
- the records of the design: each record, its fields, and the actions that write each field,
  from the system design pages or the [[behaviour-model]] the design keeps,
- the path of each mockup the delta changes.

Send one mockup per reader. A reader that runs out of room fills its last rows from memory,
and those rows read like the true ones. When several mockups share a shell, diff them first and
send the shell once, with the parts that differ. Discard every row of a reader that did not read
the whole mockup, and start a new one on a smaller part.

Keep the routes, the use cases, the grid, the code and your reasoning out. Send this, filled in:

```text
You are checking screens of a product you have never seen. Read the file named below and the
mockups it names. Open nothing else and run no command.

Brief: {path}

For each screen, list every element a person sees or uses: each button, link, menu item,
input, toggle, column, label with a value, badge and message. Leave out the controls every
dialog and grid has: close, cancel, select, sort and filter. Write a row only for what you read.
When you could not read a part, name the part instead. For each element write one row:

screen | element | kind (control, shown, entered) | rule | record.field | action

- rule: the number of the manual rule that asks for it. Write NONE when no rule does.
- record.field: the stored field it reads or writes. For a value computed from other fields,
  name each source field and the rule that says how. Write NONE when the records hold no such
  field. A control that changes no field names the action it starts.
- action: the action that writes the field, from the records section. Write NONE when no
  action writes it.

Then group the rows by record.field. Write each group where two screens give the same field a
different label, format, or editability.

Return the rows, then the groups, then a line `untraced: <count>`.
```

## Reading the result

When the reader traced to parameters because the records list no fields, that is the first
finding. The design draws screens over data it never named. Write each record's fields and the
action that writes each one, then run the trace again.

A NONE on an element the delta leaves alone, such as a shell a past release shipped, is
inherited. It goes to Found, not taken.

Each other NONE and each group is a finding. Settle each one in the design, never in the trace:

- **A control with no rule.** It is an unasked feature. Cut it from the mockup. Keep it only
  when the request names it, and then write its rule and run [[manual-first]] step 4 on it.
- **A shown or entered value with no field.** Add the field to the record with the action
  that writes it, or cut the value from the screen. A value the person enters that no action
  stores is a lost input.
- **A field no action writes.** The design names who writes it, or the screen stops showing it.
- **A field with two faces.** Pick one label, one format and one editability for the product.
  A difference the person needs gets a rule that says why.

A row the reader filled wrong is still the page's finding. The reader had what the builder
will have. Fix the page that misled it, then start a new subagent, never the same one, and send
every changed screen again. A fix on one screen can break the group of another.

Done when: one fresh reader returns `untraced: 0` and no group.

A finding that survives three rounds on the same element is a screen the design cannot carry.
Stop fixing the pages, and bring the screen to the owner as one question with the cut it
recommends.
